from ..grouping_schema import CommitGrouping
from ..models import Job
from .github import get_commit_file_changes
from .llm import ComparisonRequestError, request_commit_grouping

WEBSITE_EXTENSIONS = (".html", ".htm", ".css", ".js", ".mjs")


def build_commit_grouping(job: Job) -> dict:
    commits_by_sha = {
        commit.sha: commit
        for commit in job.repo_snapshot.commits
    }
    analyzed_commits = []

    for capture in sorted(job.captures, key=lambda item: item.position):
        commit = commits_by_sha.get(capture.commit_sha)
        if commit is None:
            raise ComparisonRequestError(
                "history_incomplete",
                "A commit in this analysis is missing from its repository history.",
            )

        changes = get_commit_file_changes(
            job.repo_snapshot.repository_url,
            commit.sha,
        )
        website_files = sorted(
            path
            for path in changes
            if path.lower().endswith(WEBSITE_EXTENSIONS)
        )
        analyzed_commits.append({
            "sha": commit.sha,
            "message": commit.message,
            "website_files": website_files,
        })

    if not analyzed_commits:
        raise ComparisonRequestError(
            "history_empty",
            "This analysis does not contain commits to group.",
        )

    grouping = request_commit_grouping(analyzed_commits)
    expected_shas = [commit["sha"] for commit in analyzed_commits]
    grouped_shas = [
        sha
        for group in grouping.groups
        for sha in group.commit_shas
    ]
    if grouped_shas != expected_shas:
        raise ComparisonRequestError(
            "invalid_grouping",
            "The AI returned groups that did not preserve the analyzed commit history.",
        )

    groups = []
    for group in grouping.groups:
        if group.likely_ui_milestone and not group.visual_significance.strip():
            raise ComparisonRequestError(
                "invalid_grouping",
                "The AI did not provide a screenshot verification recommendation for a likely UI milestone.",
            )

        members = [
            commit
            for commit in analyzed_commits
            if commit["sha"] in group.commit_shas
        ]
        groups.append({
            "title": group.title,
            "explanation": group.explanation,
            "likely_ui_milestone": group.likely_ui_milestone,
            "visual_significance": group.visual_significance,
            "members": members,
        })

    return {"groups": groups}
