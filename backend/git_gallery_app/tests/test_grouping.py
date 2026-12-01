from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from ..grouping_schema import CommitGroup, CommitGrouping
from ..services import grouping
from ..services.llm import ComparisonRequestError


class CommitGroupingTests(SimpleTestCase):
    def test_strict_schema_disallows_extra_properties(self):
        schema = CommitGrouping.model_json_schema()
        group_schema = schema["$defs"]["CommitGroup"]

        self.assertIs(schema["additionalProperties"], False)
        self.assertIs(group_schema["additionalProperties"], False)

    def setUp(self):
        self.first_sha = "a" * 40
        self.second_sha = "b" * 40
        self.job = SimpleNamespace(
            repo_snapshot=SimpleNamespace(
                repository_url="https://github.com/example/site",
                commits=[
                    SimpleNamespace(sha=self.first_sha, message="Add the page shell"),
                    SimpleNamespace(sha=self.second_sha, message="Style the header"),
                ],
            ),
            captures=[
                SimpleNamespace(commit_sha=self.second_sha, position=1),
                SimpleNamespace(commit_sha=self.first_sha, position=0),
            ],
        )
        self.file_changes = patch.object(
            grouping,
            "get_commit_file_changes",
            side_effect=[
                {"index.html": "modified", "README.md": "modified"},
                {"styles.css": "modified"},
            ],
        )
        self.file_changes.start()
        self.addCleanup(self.file_changes.stop)
        request_grouping_patch = patch.object(
            grouping,
            "request_commit_grouping",
            return_value=CommitGrouping(groups=[
                CommitGroup(
                    title="Page foundation",
                    explanation="The page shell and its header are introduced.",
                    commit_shas=[self.first_sha, self.second_sha],
                    likely_ui_milestone=True,
                    visual_significance="The header styling may change the page appearance; verify with screenshots.",
                ),
            ]),
        )
        self.request_grouping = request_grouping_patch.start()
        self.addCleanup(request_grouping_patch.stop)

    def test_returns_ordered_real_members_and_verified_website_evidence(self):
        result = grouping.build_commit_grouping(self.job)

        commits_sent_to_ai = self.request_grouping.call_args.args[0]
        self.assertEqual(
            [commit["sha"] for commit in commits_sent_to_ai],
            [self.first_sha, self.second_sha],
        )
        self.assertEqual(
            [commit["website_files"] for commit in commits_sent_to_ai],
            [["index.html"], ["styles.css"]],
        )
        self.assertEqual(
            [member["sha"] for member in result["groups"][0]["members"]],
            [self.first_sha, self.second_sha],
        )
        self.assertEqual(
            [member["message"] for member in result["groups"][0]["members"]],
            ["Add the page shell", "Style the header"],
        )

    def test_rejects_duplicate_omitted_or_reordered_commits(self):
        self.request_grouping.return_value = CommitGrouping(groups=[
            CommitGroup(
                title="Out of order",
                explanation="The history was returned incorrectly.",
                commit_shas=[self.second_sha, self.first_sha],
                likely_ui_milestone=False,
                visual_significance="",
            ),
        ])

        with self.assertRaisesRegex(ComparisonRequestError, "did not preserve"):
            grouping.build_commit_grouping(self.job)

    def test_requires_screenshot_recommendation_for_ui_milestone(self):
        self.request_grouping.return_value = CommitGrouping(groups=[
            CommitGroup(
                title="Header",
                explanation="The header stylesheet changes.",
                commit_shas=[self.first_sha, self.second_sha],
                likely_ui_milestone=True,
                visual_significance="",
            ),
        ])

        with self.assertRaisesRegex(ComparisonRequestError, "screenshot verification"):
            grouping.build_commit_grouping(self.job)
