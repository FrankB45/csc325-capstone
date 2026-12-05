from ..models import Capture, Job, Project, RepositorySnapshot, Comparison
from django.urls import reverse
from .github import parse_github_url
from django.conf import settings
import shutil


def _selection_pending(job):
    return bool(
        job
        and job.auto_select_commits
        and not job.captures
        and job.status in (Job.Status.QUEUED, Job.Status.PROCESSING)
    )


def select_project_jobs(jobs):
    """Return the active job and latest update; jobs must be ordered newest first."""
    if not jobs:
        return None, None

    # Keep analyses on newer snapshots from replacing saved results until fully successful.
    active_job = jobs[-1]
    for job in jobs:
        if job.status != Job.Status.COMPLETE or not job.captures:
            continue
        if all(
            capture.status == Capture.Status.COMPLETE and capture.screenshot_path
            for capture in job.captures
        ):
            active_job = job
            break

    newest_job = jobs[0]
    if (
        active_job is not None
        and newest_job.repo_snapshot_id == active_job.repo_snapshot_id
        and newest_job.page_path != active_job.page_path
        and newest_job.status not in (Job.Status.QUEUED, Job.Status.PROCESSING)
    ):
        # A terminal job on the same snapshot is a recapture of another HTML page.
        active_job = newest_job

    # A reopened page stays visible until a newer analysis on this snapshot takes over.
    selected_job = max(
        (
            job for job in jobs
            if job.repo_snapshot_id == active_job.repo_snapshot_id
            and job.last_selected_at is not None
        ),
        key=lambda job: (job.last_selected_at, job.pk),
        default=None,
    )
    if selected_job is not None and selected_job.last_selected_at > active_job.created_at:
        active_job = selected_job

    latest_update = jobs[0] if len(jobs) > 1 else None
    return active_job, latest_update


def _update_attempt_summary(job):
    if job is None:
        return None

    succeeded = sum(capture.status == Capture.Status.COMPLETE for capture in job.captures)
    failed = sum(capture.status == Capture.Status.FAILED for capture in job.captures)
    return {
        "job_id": str(job.pk),
        "snapshot_id": str(job.repo_snapshot_id),
        "page_path": job.page_path,
        "status": job.status,
        "selection_pending": _selection_pending(job),
        "error_message": job.error_message,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
        "progress": {
            "total": len(job.captures),
            "processed": succeeded + failed,
            "succeeded": succeeded,
            "failed": failed,
        },
        "captures": [
            {
                "commit_sha": capture.commit_sha,
                "position": capture.position,
                "status": capture.status,
                "error_message": capture.error_message,
            }
            for capture in sorted(job.captures, key=lambda item: item.position)
        ],
    }


def get_project_details(project):
    result = {
        "id": str(project.pk),
        "name": project.name,
        "repository_url": project.repository_url,
        "created_at": project.created_at,
        "analysis": None,
        "update_attempt": None,
    }

    jobs = list(
        Job.objects
        .filter(repo_snapshot__project=project)
        .order_by("-created_at", "-pk")
    )
    job, latest_update = select_project_jobs(jobs)
    result["update_attempt"] = _update_attempt_summary(latest_update)

    if job is None:
        return result

    snapshot = job.repo_snapshot
    commits_by_sha = {
        commit.sha: commit
        for commit in snapshot.commits
    }

    commits = []

    for capture in sorted(job.captures, key=lambda item: item.position):
        commit = commits_by_sha[capture.commit_sha]
        screenshot_url = None

        if (
            capture.status == Capture.Status.COMPLETE
            and capture.screenshot_path
        ):
            screenshot_url = reverse(
                "get-capture-image",
                kwargs={
                    "job_id": str(job.pk),
                    "position": capture.position,
                },
            )
        commits.append({
            "sha": commit.sha,
            "message": commit.message,
            "author_name": commit.author_name,
            "date": commit.committed_at,
            "position": capture.position,
            "status": capture.status,
            "error_message": capture.error_message,
            "screenshot_url": screenshot_url,
        })

    succeeded = sum(
        capture.status == Capture.Status.COMPLETE
        for capture in job.captures
    )
    failed = sum(
        capture.status == Capture.Status.FAILED
        for capture in job.captures
    )

    available_pages = list(snapshot.available_pages or [])
    if not available_pages:
        available_pages = [job.page_path]

    result["analysis"] = {
        "job_id": str(job.pk),
        "snapshot_id": str(snapshot.pk),
        "page_path": job.page_path,
        "default_page": snapshot.default_page or job.page_path,
        "available_pages": available_pages,
        "status": job.status,
        "selection_pending": _selection_pending(job),
        "error_message": job.error_message,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
        "progress": {
            "total": len(job.captures),
            "processed": succeeded + failed,
            "succeeded": succeeded,
            "failed": failed,
        },
        "commits": commits,
    }

    return result

def get_project_summaries():
    projects = list(Project.objects.order_by("-created_at", "-pk"))
    if not projects:
        return []

    snapshot_projects = dict(
        RepositorySnapshot.objects.filter(
            project_id__in=[project.pk for project in projects]
        ).values_list("pk", "project_id")
    )

    jobs = Job.objects.filter(
        repo_snapshot_id__in=list(snapshot_projects)
    ).order_by("-created_at", "-pk")

    project_jobs = {}
    for job in jobs:
        project_id = snapshot_projects[job.repo_snapshot_id]
        project_jobs.setdefault(project_id, []).append(job)

    summaries = []
    for project in projects:
        active_job, latest_update = select_project_jobs(project_jobs.get(project.pk, []))
        summary = _project_summary(project, active_job)
        summary["update_attempt"] = _update_attempt_summary(latest_update)
        summaries.append(summary)
    return summaries


def _project_summary(project, job):
    captures = job.captures if job else []
    try:
        repository_owner, repository_name = parse_github_url(project.repository_url)
    except ValueError:
        repository_owner, repository_name = None, None

    succeeded = sum(
        c.status == Capture.Status.COMPLETE
        for c in captures
    )
    failed = sum(
        c.status == Capture.Status.FAILED
        for c in captures
    )

    thumbnail = max(
        (
            c for c in captures
            if c.status == Capture.Status.COMPLETE and c.screenshot_path
        ),
        key=lambda c: c.position,
        default=None,
    )

    activity_times = [project.created_at]

    if job:
        activity_times.extend(
            value for value in [
                job.created_at,
                job.started_at,
                job.completed_at,
                *[c.completed_at for c in captures],
            ]
            if value is not None
        )

    return {
        "id": str(project.pk),
        "name": project.name,
        "repository_url": project.repository_url,
        "repository_owner": repository_owner,
        "repository_name": repository_name,
        "job_id": str(job.pk) if job else None,
        "snapshot_id": str(job.repo_snapshot_id) if job else None,
        "updated_at": max(activity_times),
        "status": job.status if job else None,
        "selection_pending": _selection_pending(job),
        "page_path": job.page_path if job else None,
        "progress": {
            "total": len(captures),
            "processed": succeeded + failed,
            "succeeded": succeeded,
            "failed": failed,
        },
        "thumbnail_url": (
            reverse(
                "get-capture-image",
                kwargs={
                    "job_id": str(job.pk),
                    "position": thumbnail.position,
                },
            )
            if thumbnail else None
        ),
    }

class ProjectBusyError(Exception):
    pass


def delete_project(project):
    """Delete a project, its snapshots, jobs, and screenshot files."""
    snapshot_ids = list(
        RepositorySnapshot.objects
        .filter(project=project)
        .values_list("pk", flat=True)
    )
    jobs = list(Job.objects.filter(repo_snapshot_id__in=snapshot_ids))

    # The worker keeps saving progress to a job, so don't pull it out from under it.
    if any(job.status in (Job.Status.QUEUED, Job.Status.PROCESSING) for job in jobs):
        raise ProjectBusyError("This project is still being processed. Try again once it finishes.")

    job_ids = [str(job.pk) for job in jobs]
    # Checks for busy comparisons after jobs
    if Comparison.objects.filter(
    capture_job_id__in=[job.pk for job in jobs],
    status__in=[
        Comparison.Status.QUEUED,
        Comparison.Status.PROCESSING,
    ],
    ).exists():
        raise ProjectBusyError(
            "A comparison is still being processed. "
            "Try again once it finishes."
        )

    Job.objects.filter(repo_snapshot_id__in=snapshot_ids).delete()
    RepositorySnapshot.objects.filter(pk__in=snapshot_ids).delete()
    project.delete()

    # Best effort: a leftover folder shouldn't make the delete fail.
    root = settings.SCREENSHOT_ROOT.resolve()
    for job_id in job_ids:
        folder = (root / job_id).resolve()
        if folder.is_relative_to(root) and folder != root:
            shutil.rmtree(folder, ignore_errors=True)
