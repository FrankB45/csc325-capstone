from django.conf import settings

from ..visual_selection_schema import VisualCommitSelection
from .github import get_commit_history, get_commit_visual_changes
from .llm import ComparisonRequestError, request_visual_commit_selection


def select_visual_commits(repo_url: str) -> list[str]:
    commits = get_commit_history(repo_url)
    if len(commits) <= 10:
        return [commit["sha"] for commit in commits]
    if not settings.OPENAI_API_KEY or not settings.OPENAI_MODEL:
        raise ComparisonRequestError(
            "configuration_missing",
            "AI commit selection is unavailable because its configuration is missing.",
        )

    candidates = []
    for commit in commits:
        candidates.append({
            "sha": commit["sha"],
            "message": commit["message"][:200],
            "changes": get_commit_visual_changes(repo_url, commit["sha"]),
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
