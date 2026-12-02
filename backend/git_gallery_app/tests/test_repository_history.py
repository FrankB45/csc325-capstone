import json
from unittest import TestCase
from unittest.mock import patch

import requests

from ..services.github import (
    check_repository_history,
    get_commit_file_changes,
    get_commit_visual_changes,
    get_commit_shas_for_path,
    get_page_change_shas,
    get_repository_information,
)
class RepositoryHistoryTests(TestCase):
    def setUp(self):
        self.repo_url = "https://github.com/example/site"
        self.repository_data = {
            "name": "site",
            "full_name": "example/site",
            "description": "A static website",
            "default_branch": "main",
            "html_url": self.repo_url,
        }
        request_patch = patch("git_gallery_app.services.github.requests.get")
        self.mock_get = request_patch.start()
        self.addCleanup(request_patch.stop)
        self.mock_get.side_effect = AssertionError("Unexpected GitHub request.")

    def make_response(self, data, status_code=200, next_page=None):
        """Use a real Response so JSON, HTTP errors, and Link parsing are exercised."""
        response = requests.Response()
        response.status_code = status_code
        response.url = "https://api.github.com/repos/example/site/commits"
        response._content = json.dumps(data).encode("utf-8")
        if next_page is not None:
            response.headers["Link"] = (
                f'<{response.url}?sha=main&per_page=50&page={next_page}>; rel="next"'
            )
        return response

    def make_commits(self, count, start=1):
        return [{"sha": f"commit-{number}"} for number in range(start, start + count)]

    def check_history(self, *commit_responses):
        self.mock_get.side_effect = [
            self.make_response(self.repository_data),
            *commit_responses,
        ]
        return check_repository_history(self.repo_url)

    def test_missing_default_branch_is_rejected_without_requesting_commits(self):
        for default_branch in (None, "", "   "):
            with self.subTest(default_branch=default_branch):
                self.mock_get.reset_mock()
                self.repository_data["default_branch"] = default_branch
                result = self.check_history()

                self.assertEqual(result["history_status"], "rejected")
                self.assertIn("no usable default branch", result["reason"])
                self.assertEqual(self.mock_get.call_count, 1)

    def test_zero_commits_is_rejected(self):
        result = self.check_history(self.make_response([]))

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("no commits", result["reason"])

    def test_one_commit_passes_history_only(self):
        result = self.check_history(self.make_response(self.make_commits(1)))

        self.assertEqual(result["history_status"], "passed")
        self.assertEqual(result["commit_count"], 1)
        self.assertIn("HTML-page and unsupported-dependency checks", result["reason"])
        self.assertNotIn("compatible", result)

    def test_get_commit_file_changes_returns_paths_and_statuses(self):
        commit_sha = "a" * 40
        self.mock_get.side_effect = [
            self.make_response({
                "files": [
                    {"filename": "index.html", "status": "modified"},
                    {"filename": "pages/about.html", "status": "added"},
                    {"filename": "old.html", "status": "removed"},
                    {"filename": "work.html", "status": "renamed"},
                ],
            })
        ]

        changes = get_commit_file_changes(self.repo_url, commit_sha)

        self.assertEqual(changes, {
            "index.html": "modified",
            "pages/about.html": "added",
            "old.html": "removed",
            "work.html": "renamed",
        })
        self.mock_get.assert_called_once()
        self.assertEqual(
            self.mock_get.call_args.args[0],
            f"https://api.github.com/repos/example/site/commits/{commit_sha}",
        )

    def test_get_commit_file_changes_rejects_incomplete_response(self):
        self.mock_get.side_effect = [self.make_response({})]

        with self.assertRaisesRegex(ValueError, "incomplete commit file listing"):
            get_commit_file_changes(self.repo_url, "a" * 40)

    def test_get_commit_visual_changes_prioritizes_website_files_and_reports_churn(self):
        commit_sha = "c" * 40
        self.mock_get.side_effect = [self.make_response({
            "files": [
                {
                    "filename": "docs/guide.md",
                    "status": "modified",
                    "additions": 100,
                    "deletions": 5,
                    "changes": 105,
                },
                {
                    "filename": "assets/hero.svg",
                    "status": "modified",
                    "additions": 12,
                    "deletions": 3,
                    "changes": 15,
                },
            ],
        })]

        changes = get_commit_visual_changes(self.repo_url, commit_sha)

        self.assertEqual(changes["files_changed"], 2)
        self.assertEqual(changes["additions"], 112)
        self.assertEqual(changes["deletions"], 8)
        self.assertEqual(changes["visual_files_changed"], 1)
        self.assertEqual(changes["visual_additions"], 12)
        self.assertEqual(changes["visual_deletions"], 3)
        self.assertEqual([item["path"] for item in changes["files"]], ["assets/hero.svg"])

    def test_get_commit_visual_changes_reports_selected_page_status(self):
        for status, expected in (
            ("added", True),
            ("modified", True),
            ("renamed", True),
            ("removed", False),
        ):
            with self.subTest(status=status):
                self.mock_get.side_effect = [self.make_response({
                    "files": [{
                        "filename": "index.html",
                        "status": status,
                        "additions": 1,
                        "deletions": 0,
                        "changes": 1,
                    }],
                })]

                changes = get_commit_visual_changes(
                    self.repo_url,
                    "c" * 40,
                    page_path="index.html",
                )

                self.assertEqual(changes["page_changed"], expected)

    def test_get_commit_shas_for_path_uses_snapshot_ref(self):
        snapshot_sha = "b" * 40
        commit_sha = "a" * 40
        self.mock_get.side_effect = [self.make_response([{"sha": commit_sha}])]

        shas = get_commit_shas_for_path(
            self.repo_url,
            "pages/about us.html",
            ref=snapshot_sha,
        )

        self.assertEqual(shas, {commit_sha})
        self.assertEqual(self.mock_get.call_args.kwargs["params"], {
            "path": "pages/about us.html",
            "sha": snapshot_sha,
            "per_page": 51,
        })

    @patch("git_gallery_app.services.github.time.sleep")
    def test_github_get_retries_transient_ssl_errors(self, sleep):
        commit_sha = "a" * 40
        self.mock_get.side_effect = [
            requests.exceptions.SSLError("unexpected TLS EOF"),
            self.make_response([{"sha": commit_sha}]),
        ]

        shas = get_commit_shas_for_path(
            self.repo_url,
            "index.html",
            ref="b" * 40,
        )

        self.assertEqual(shas, {commit_sha})
        self.assertEqual(self.mock_get.call_count, 2)
        sleep.assert_called_once_with(0.5)

    @patch("git_gallery_app.services.github.time.sleep")
    def test_github_get_stops_after_bounded_transient_failures(self, sleep):
        self.mock_get.side_effect = requests.exceptions.SSLError("unexpected TLS EOF")

        with self.assertRaises(requests.exceptions.SSLError):
            get_commit_shas_for_path(
                self.repo_url,
                "index.html",
                ref="b" * 40,
            )

        self.assertEqual(self.mock_get.call_count, 5)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list],
            [0.5, 1.0, 2.0, 4.0],
        )

    @patch("git_gallery_app.services.github.get_commit_file_changes")
    @patch("git_gallery_app.services.github.get_commit_shas_for_path")
    def test_get_page_change_shas_keeps_add_modify_and_rename(
        self, get_path_shas, get_file_changes
    ):
        shas = [f"{index:040x}" for index in range(4)]
        get_path_shas.return_value = set(shas)
        statuses = dict(zip(shas, ("added", "modified", "renamed", "removed")))
        get_file_changes.side_effect = lambda _url, sha: {
            "pages/about.html": statuses[sha]
        }

        selected = get_page_change_shas(
            self.repo_url,
            "pages/about.html",
            ref="f" * 40,
        )

        self.assertEqual(selected, set(shas[:3]))
        get_path_shas.assert_called_once_with(
            self.repo_url,
            "pages/about.html",
            ref="f" * 40,
        )
        self.assertEqual(get_file_changes.call_count, 4)

    def test_fifty_commits_without_a_next_page_passes(self):
        result = self.check_history(self.make_response(self.make_commits(50)))

        self.assertEqual(result["history_status"], "passed")
        self.assertEqual(result["commit_count"], 50)
        self.assertEqual(self.mock_get.call_count, 2)

    def test_fifty_one_commits_across_pages_is_rejected(self):
        result = self.check_history(
            self.make_response(self.make_commits(50), next_page=2),
            self.make_response(self.make_commits(1, start=51)),
        )

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("50-commit limit", result["reason"])
        self.assertEqual(self.mock_get.call_count, 3)
        # Rejected histories are not reported as having an exact total count.
        self.assertNotIn("commit_count", result)

    def test_fifty_commits_across_shorter_pages_passes(self):
        result = self.check_history(
            self.make_response(self.make_commits(30), next_page=2),
            self.make_response(self.make_commits(20, start=31)),
        )

        self.assertEqual(result["history_status"], "passed")
        self.assertEqual(result["commit_count"], 50)
        self.assertEqual(self.mock_get.call_count, 3)

    def test_fifty_one_commits_across_shorter_pages_is_rejected(self):
        result = self.check_history(
            self.make_response(self.make_commits(30), next_page=2),
            self.make_response(self.make_commits(21, start=31)),
        )

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("50-commit limit", result["reason"])

    def test_stops_requesting_pages_after_exceeding_limit(self):
        result = self.check_history(
            self.make_response(self.make_commits(50), next_page=2),
            self.make_response(self.make_commits(50, start=51), next_page=3),
        )

        self.assertEqual(result["history_status"], "rejected")
        self.assertEqual(self.mock_get.call_count, 3)

    def test_uses_default_branch_then_pins_later_pages_to_its_head_commit(self):
        self.repository_data["default_branch"] = "release/site"
        self.check_history(
            self.make_response(self.make_commits(30), next_page=2),
            self.make_response(self.make_commits(20, start=31)),
        )

        first_page = self.mock_get.call_args_list[1]
        second_page = self.mock_get.call_args_list[2]
        self.assertEqual(
            first_page.args, ("https://api.github.com/repos/example/site/commits",)
        )
        self.assertEqual(
            first_page.kwargs["params"],
            {"sha": "release/site", "per_page": 50, "page": 1},
        )
        self.assertEqual(
            second_page.kwargs["params"],
            {"sha": "commit-1", "per_page": 50, "page": 2},
        )
        self.assertEqual(second_page.args, first_page.args)
        self.assertEqual(first_page.kwargs["timeout"], 10)
        self.assertEqual(second_page.kwargs["timeout"], 10)

    def test_missing_default_branch_history_is_rejected(self):
        result = self.check_history(self.make_response({}, status_code=404))

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("Default-branch history was not found", result["reason"])

    def test_github_empty_repository_conflict_is_rejected(self):
        result = self.check_history(
            self.make_response({"message": "Git Repository is empty."}, status_code=409)
        )

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("no commits", result["reason"])

    def test_other_conflicts_are_upstream_failures(self):
        result = self.check_history(
            self.make_response({"message": "Another conflict"}, status_code=409)
        )

        self.assertEqual(result["history_status"], "unavailable")
        self.assertIn("Try again", result["reason"])

    def test_upstream_http_failures_do_not_reject_or_pass_history(self):
        for status_code in (401, 403, 422, 429, 500, 503):
            with self.subTest(status_code=status_code):
                result = self.check_history(self.make_response({}, status_code=status_code))

                self.assertEqual(result["history_status"], "unavailable")
                self.assertIn("Try again", result["reason"])

    def test_second_page_failure_does_not_pass_partial_history(self):
        result = self.check_history(
            self.make_response(self.make_commits(50), next_page=2),
            self.make_response({}, status_code=500),
        )

        self.assertEqual(result["history_status"], "unavailable")
        self.assertNotIn("commit_count", result)

    @patch("git_gallery_app.services.github.time.sleep")
    def test_timeout_and_connection_failure_are_unavailable(self, _sleep):
        for error in (requests.Timeout(), requests.ConnectionError()):
            with self.subTest(error=type(error).__name__):
                self.mock_get.side_effect = [
                    self.make_response(self.repository_data),
                    error,
                    error,
                    error,
                    error,
                    error,
                ]
                result = check_repository_history(self.repo_url)

                self.assertEqual(result["history_status"], "unavailable")
                self.assertIn("Try again", result["reason"])

    def test_invalid_commit_json_is_unavailable(self):
        response = self.make_response([])
        response._content = b"not JSON"

        result = self.check_history(response)

        self.assertEqual(result["history_status"], "unavailable")

    def test_invalid_commit_payload_is_unavailable(self):
        for payload in ({"message": "Unexpected object"}, [None], [{}], [{"sha": ""}]):
            with self.subTest(payload=payload):
                result = self.check_history(self.make_response(payload))

                self.assertEqual(result["history_status"], "unavailable")

    def test_empty_page_with_next_link_is_unavailable(self):
        result = self.check_history(self.make_response([], next_page=2))

        self.assertEqual(result["history_status"], "unavailable")

    def test_repository_lookup_failures_are_handled(self):
        cases = ((404, "rejected"), (403, "unavailable"), (500, "unavailable"))
        for status_code, expected_status in cases:
            with self.subTest(status_code=status_code):
                self.mock_get.side_effect = [self.make_response({}, status_code=status_code)]

                result = check_repository_history(self.repo_url)

                self.assertEqual(result["history_status"], expected_status)

    def test_malformed_repository_information_is_unavailable(self):
        for payload in ({}, [], {**self.repository_data, "default_branch": 123}):
            with self.subTest(payload=payload):
                self.mock_get.side_effect = [self.make_response(payload)]

                result = check_repository_history(self.repo_url)

                self.assertEqual(result["history_status"], "unavailable")

    def test_invalid_repository_json_is_unavailable(self):
        response = self.make_response({})
        response._content = b"not JSON"
        self.mock_get.side_effect = [response]

        result = check_repository_history(self.repo_url)

        self.assertEqual(result["history_status"], "unavailable")

    def test_invalid_url_is_rejected_before_any_github_request(self):
        result = check_repository_history("https://example.com/owner/repo")

        self.assertEqual(result["history_status"], "rejected")
        self.assertIn("GitHub URL", result["reason"])
        self.mock_get.assert_not_called()

    def test_existing_repository_information_result_is_preserved(self):
        self.mock_get.side_effect = [self.make_response(self.repository_data)]

        result = get_repository_information(self.repo_url)

        self.assertEqual(result, {
            "name": "site",
            "full_name": "example/site",
            "description": "A static website",
            "default_branch": "main",
            "url": self.repo_url,
        })
        self.assertEqual(self.mock_get.call_count, 1)
