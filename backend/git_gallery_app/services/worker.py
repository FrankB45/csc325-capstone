import json
import logging
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from django.conf import settings
from django.utils import timezone

from ..capture.spec import CaptureSpec
from ..models import Capture, Job
from .github import parse_github_url
from .llm import ComparisonRequestError
from .visual_selection import select_visual_commits

logger = logging.getLogger(__name__)

# Generous: download (up to 60s of silence) + page load (30s) + screenshot (30s).
CAPTURE_TIMEOUT_SECONDS = 120

# Shown to users when the child crashed. The real details go to the log, never the UI.
UNEXPECTED_ERROR = "Something went wrong while capturing this commit."
def final_status(captures: list[Capture]) -> str:
    """Decide a finished job's overall status from its captures.

    Every capture must already be COMPLETE or FAILED when this is called.
    """

    finished_statuses = {Capture.Status.COMPLETE, Capture.Status.FAILED}

    # Calling this too early is a bug in the worker, so fail loudly
    # instead of guessing an answer.
    if any(capture.status not in finished_statuses for capture in captures):
        raise ValueError("final_status() was called before every capture finished.")

    # AI-selection jobs populate captures before final_status runs.
    if not captures:
        return Job.Status.FAILED

    completed_count = sum(
        1 for capture in captures
        if capture.status == Capture.Status.COMPLETE
    )

    if completed_count == len(captures):
        return Job.Status.COMPLETE
    if completed_count > 0:
        return Job.Status.PARTIALLY_COMPLETE
    return Job.Status.FAILED

def run_capture_in_child(spec: CaptureSpec) -> dict:
    """Own the workspace, run the child, and publish a successful screenshot."""
    final_path = Path(spec.out_path).resolve()
    final_path.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="capture-", dir=final_path.parent) as tmp:
        temporary_image = Path(tmp) / "capture.png"
        child_spec = replace(spec, out_path=str(temporary_image))

        outcome = _run_capture_process(child_spec)
        if not outcome["ok"]:
            return outcome

        if not temporary_image.is_file():
            logger.error(
                "Capture child for %s reported success without an image",
                spec.sha,
            )
            return {"ok": False, "error": UNEXPECTED_ERROR}

        temporary_image.replace(final_path)
        return outcome

def _run_capture_process(spec: CaptureSpec) -> dict:
    """Run one capture in a separate process. ALWAYS returns {"ok": ..., ...}.

    Turns every way the child can go wrong (hang, crash, garbage output)
    into a normal failed result, so process_job never has to care how it failed.
    """
    try:
        result = subprocess.run(
            [sys.executable, "-m", "git_gallery_app.capture.cli"],
            input=json.dumps(asdict(spec)),   # the spec goes in on stdin
            capture_output=True,              # collect stdout and stderr instead of printing them
            text=True,                        # str instead of bytes
            timeout=CAPTURE_TIMEOUT_SECONDS,  # kill the child if it runs longer than this
            cwd=settings.BASE_DIR,            # backend/, so "-m git_gallery_app..." can be found
        )
    except subprocess.TimeoutExpired:
        logger.warning("Capture of %s timed out after %ss", spec.sha, CAPTURE_TIMEOUT_SECONDS)
        return {"ok": False, "error": "This capture took too long and was stopped."}

    if result.returncode != 0:
        logger.error(
            "Capture child for %s exited with code %s. stderr:\n%s",
            spec.sha, result.returncode, result.stderr,
        )
        return {"ok": False, "error": UNEXPECTED_ERROR}

    try:
        outcome = json.loads(result.stdout)
    except json.JSONDecodeError:
        logger.error("Capture child for %s printed invalid JSON: %r", spec.sha, result.stdout)
        return {"ok": False, "error": UNEXPECTED_ERROR}

    if not isinstance(outcome, dict) or not isinstance(outcome.get("ok"), bool):
        logger.error("Capture child for %s printed an unexpected result: %r", spec.sha, outcome)
        return {"ok": False, "error": UNEXPECTED_ERROR}

    return outcome


def process_job(job: Job, run_capture=run_capture_in_child) -> None:
    """Select commits when needed, then capture each one while saving progress."""
    if job.auto_select_commits and not job.captures:
        if not _select_job_commits(job):
            return

    owner, repo = parse_github_url(job.repo_snapshot.repository_url)

    for capture in job.captures:
        # Finished captures are final. This lets a requeued job resume where it left off.
        if capture.status in (Capture.Status.COMPLETE, Capture.Status.FAILED):
            continue

        # 1. Tell the world this capture is running, and clear leftovers from any earlier attempt.
        capture.status = Capture.Status.PROCESSING
        capture.error_message = ""
        capture.screenshot_path = ""
        _save_progress(job)

        # 2. Run it.
        relative_path = f"{job.pk}/{capture.position:02d}-{capture.commit_sha[:7]}.png"
        spec = CaptureSpec(
            owner=owner,
            repo=repo,
            sha=capture.commit_sha,
            page_path=job.page_path,
            out_path=str(settings.SCREENSHOT_ROOT / relative_path),
            width=job.viewport_width,
            height=job.viewport_height,
            full_page=job.full_page,
        )
        outcome = run_capture(spec)

        # 3. Record the result.
        if outcome["ok"]:
            capture.status = Capture.Status.COMPLETE
            capture.screenshot_path = relative_path
        else:
            capture.status = Capture.Status.FAILED
            capture.error_message = outcome.get("error") or UNEXPECTED_ERROR
        capture.completed_at = timezone.now()
        _save_progress(job)

    job.status = final_status(job.captures)
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "completed_at"])

def _select_job_commits(job: Job) -> bool:
    history = [
        {"sha": commit.sha, "message": commit.message}
        for commit in sorted(job.repo_snapshot.commits, key=lambda item: item.position)
    ]
    try:
        selected_shas = select_visual_commits(
            job.repo_snapshot.repository_url,
            page_path=job.page_path,
            history=history,
            ref=job.repo_snapshot.head_sha,
            heartbeat=lambda: _save_heartbeat(job),
        )
    except ComparisonRequestError as error:
        _fail_selection(job, str(error))
        return False
    except requests.HTTPError as error:
        response = error.response
        status_code = response.status_code if response is not None else None
        remaining = (
            response.headers.get("X-RateLimit-Remaining")
            if response is not None
            else None
        )
        rate_limited = (
            status_code == 429
            or (
                status_code == 403
                and (
                    remaining == "0"
                    or (
                        response is not None
                        and "rate limit" in response.text.lower()
                    )
                )
            )
        )
        if rate_limited:
            message = "GitHub's API rate limit was reached while selecting commits. Try again later."
        elif status_code == 401:
            message = "GitHub rejected the backend token while retrieving commit changes. Check GITHUB_TOKEN."
        elif status_code == 403:
            message = "GitHub denied access to commit changes. Check repository access and the backend GitHub token."
        elif status_code is not None:
            message = f"GitHub returned HTTP {status_code} while retrieving commit changes. Try again."
        else:
            message = "GitHub rejected the request for commit changes. Try again."
        logger.warning(
            "GitHub request failed during AI commit selection (status=%s, rate-limit remaining=%s)",
            status_code,
            remaining,
            exc_info=True,
        )
        _fail_selection(job, message)
        return False
    except requests.exceptions.SSLError:
        logger.exception("HTTPS connection to GitHub failed during AI commit selection")
        _fail_selection(
            job,
            "Could not establish a secure HTTPS connection to GitHub after retries. "
            "Check network or proxy settings and try again.",
        )
        return False
    except requests.Timeout:
        logger.exception("GitHub request timed out during AI commit selection")
        _fail_selection(
            job,
            "GitHub did not respond before the commit-selection request timed out. Try again.",
        )
        return False
    except requests.ConnectionError:
        logger.exception("GitHub request failed during AI commit selection")
        _fail_selection(
            job,
            "Could not connect to GitHub while retrieving commit changes. Try again.",
        )
        return False
    except requests.RequestException:
        logger.exception("GitHub request failed during AI commit selection")
        _fail_selection(job, "GitHub could not complete a commit-selection request. Try again.")
        return False
    except ValueError as error:
        _fail_selection(job, str(error))
        return False

    commits_by_sha = {commit.sha: commit for commit in job.repo_snapshot.commits}
    if (
        not selected_shas
        or len(selected_shas) > 10
        or len(selected_shas) != len(set(selected_shas))
        or any(sha not in commits_by_sha for sha in selected_shas)
    ):
        _fail_selection(job, "AI could not select any commits that changed the selected page.")
        return False

    selected_commits = sorted(
        (commits_by_sha[sha] for sha in selected_shas),
        key=lambda commit: commit.position,
    )
    job.captures = [
        Capture(commit_sha=commit.sha, position=position)
        for position, commit in enumerate(selected_commits)
    ]
    _save_progress(job)
    return True


def _fail_selection(job: Job, message: str) -> None:
    job.status = Job.Status.FAILED
    job.error_message = message
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "error_message", "completed_at"])


def _save_heartbeat(job: Job) -> None:
    job.heartbeat_at = timezone.now()
    job.save(update_fields=["heartbeat_at"])


def _save_progress(job: Job) -> None:
    # Every progress save doubles as a heartbeat: "this worker is still alive".
    job.heartbeat_at = timezone.now()
    job.save(update_fields=["captures", "heartbeat_at"])