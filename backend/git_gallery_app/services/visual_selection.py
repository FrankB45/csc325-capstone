from collections.abc import Callable

from django.conf import settings

from ..visual_selection_schema import VisualCommitSelection
from .github import (
    get_commit_history,
    get_commit_shas_for_path,
    get_commit_visual_changes,
)
from .llm import ComparisonRequestError, request_visual_commit_selection


def select_visual_commits(
    repo_url: str,
    *,
    page_path: str | None = None,
    history: list[dict] | None = None,
    ref: str | None = None,
    heartbeat: Callable[[], None] | None = None,
) -> list[str]:
    commits = get_commit_history(repo_url) if history is None else history
    visual_changes_by_sha = {}
    if page_path is not None:
        if not commits and ref is None:
            return []
        page_ref = ref if ref is not None else commits[-1]["sha"]
        page_shas = get_commit_shas_for_path(repo_url, page_path, ref=page_ref)
        page_commits = [
            commit for commit in commits
            if commit["sha"] in page_shas
        ]
        commits = []
        for commit in page_commits:
            changes = get_commit_visual_changes(
                repo_url,
                commit["sha"],
                page_path=page_path,
            )
            if heartbeat is not None:
                heartbeat()
            if changes.pop("page_changed", False):
                visual_changes_by_sha[commit["sha"]] = changes
                commits.append(commit)

    if len(commits) <= 10:
        return [commit["sha"] for commit in commits]
    if not settings.OPENAI_API_KEY or not settings.OPENAI_MODEL:
        raise ComparisonRequestError(
            "configuration_missing",
            "AI commit selection is unavailable because its configuration is missing.",
        )

    candidates = []
    for commit in commits:
        changes = visual_changes_by_sha.get(commit["sha"])
        if changes is None:
            changes = get_commit_visual_changes(repo_url, commit["sha"])
            if heartbeat is not None:
                heartbeat()
        candidates.append({
            "sha": commit["sha"],
            "message": commit["message"][:200],
            "changes": changes,
        })

    selection = request_visual_commit_selection(candidates)
    selected_shas = selection.selected_shas
    known_shas = {commit["sha"] for commit in commits}
    if (
        len(set(selected_shas)) != 10
        or any(sha not in known_shas for sha in selected_shas)
    ):
        raise ComparisonRequestError(
            "invalid_visual_selection",
            "The AI returned a selection that does not match this repository's history.",
        )

    selected = set(selected_shas)
    return [commit["sha"] for commit in commits if commit["sha"] in selected]
