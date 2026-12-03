import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient
from django.urls import reverse
from openai import APIStatusError

from ..services import llm, visual_selection
from ..services.llm import ComparisonRequestError
from ..visual_selection_schema import VisualCommitSelection


def commits(count):
    return [
        {"sha": f"{index:040x}", "message": f"Commit {index}", "date": "2026-01-01T00:00:00Z"}
        for index in range(count)
    ]


@override_settings(OPENAI_API_KEY="test-key", OPENAI_MODEL="test-model")
class VisualCommitSelectionTests(SimpleTestCase):
    @patch("git_gallery_app.services.visual_selection.request_visual_commit_selection")
    @patch("git_gallery_app.services.visual_selection.get_commit_visual_changes")
    @patch("git_gallery_app.services.visual_selection.get_commit_history")
    def test_selects_all_when_history_has_ten_or_fewer(
        self, get_history, get_changes, request_selection
    ):
        history = commits(10)
        get_history.return_value = history

        selected = visual_selection.select_visual_commits("https://github.com/example/site")

        self.assertEqual(selected, [commit["sha"] for commit in history])
        get_changes.assert_not_called()
        request_selection.assert_not_called()

    @patch("git_gallery_app.services.visual_selection.request_visual_commit_selection")
    @patch("git_gallery_app.services.visual_selection.get_commit_visual_changes")
    @patch("git_gallery_app.services.visual_selection.get_commit_history")
    def test_ai_selection_is_validated_and_returned_in_history_order(
        self, get_history, get_changes, request_selection
    ):
        history = commits(12)
        get_history.return_value = history
        get_changes.return_value = {"files_changed": 1}
        request_selection.return_value = VisualCommitSelection(
            selected_shas=[history[index]["sha"] for index in range(11, 1, -1)]
        )

        selected = visual_selection.select_visual_commits("https://github.com/example/site")

        self.assertEqual(selected, [commit["sha"] for commit in history[2:]])
        self.assertEqual(get_changes.call_count, 12)
        self.assertEqual(len(request_selection.call_args.args[0]), 12)

    @patch("git_gallery_app.services.visual_selection.request_visual_commit_selection")
    @patch("git_gallery_app.services.visual_selection.get_commit_visual_changes")
    @patch("git_gallery_app.services.visual_selection.get_commit_history")
    def test_rejects_repeated_ai_commit_shas(
        self, get_history, get_changes, request_selection
    ):
        history = commits(11)
        get_history.return_value = history
        get_changes.return_value = {"files_changed": 1}
        request_selection.return_value = VisualCommitSelection(
            selected_shas=[history[0]["sha"]] * 10
        )

        with self.assertRaisesRegex(ComparisonRequestError, "does not match"):
            visual_selection.select_visual_commits("https://github.com/example/site")

    @patch("git_gallery_app.services.visual_selection.get_commit_shas_for_path")
    @patch("git_gallery_app.services.visual_selection.request_visual_commit_selection")
    @patch("git_gallery_app.services.visual_selection.get_commit_visual_changes")
    @patch("git_gallery_app.services.visual_selection.get_commit_history")
    def test_ai_selection_only_ranks_commits_that_changed_the_page(
        self, get_history, get_changes, request_selection, get_path_shas
    ):
        history = commits(12)
        eligible = history[1:]
        get_history.return_value = history
        get_path_shas.return_value = {commit["sha"] for commit in eligible}
        get_changes.side_effect = lambda *args, **kwargs: {
            "files_changed": 1,
            "page_changed": True,
        }
        request_selection.return_value = VisualCommitSelection(
            selected_shas=[commit["sha"] for commit in eligible[1:]]
        )

        selected = visual_selection.select_visual_commits(
            "https://github.com/example/site",
            page_path="index.html",
        )

        self.assertEqual(selected, [commit["sha"] for commit in eligible[1:]])
        get_path_shas.assert_called_once_with(
            "https://github.com/example/site",
            "index.html",
            ref=history[-1]["sha"],
        )
        self.assertEqual(get_changes.call_count, 11)
        self.assertTrue(all(
            call.kwargs["page_path"] == "index.html"
            for call in get_changes.call_args_list
        ))
        self.assertEqual(len(request_selection.call_args.args[0]), 11)

    @patch("git_gallery_app.services.visual_selection.get_commit_shas_for_path")
    @patch("git_gallery_app.services.visual_selection.get_commit_visual_changes")
    @patch("git_gallery_app.services.visual_selection.request_visual_commit_selection")
    @patch("git_gallery_app.services.visual_selection.get_commit_history")
    def test_worker_selection_uses_the_persisted_snapshot_history_and_head(
        self, get_history, request_selection, get_changes, get_path_shas
    ):
        history = commits(12)
        eligible = history[1:]
        get_path_shas.return_value = {commit["sha"] for commit in eligible}
        get_changes.side_effect = lambda *args, **kwargs: {
            "files_changed": 1,
            "page_changed": True,
        }
        request_selection.return_value = VisualCommitSelection(
            selected_shas=[commit["sha"] for commit in eligible[1:]]
        )

        selected = visual_selection.select_visual_commits(
            "https://github.com/example/site",
            page_path="index.html",
            history=history,
            ref="f" * 40,
        )

        self.assertEqual(selected, [commit["sha"] for commit in eligible[1:]])
        get_history.assert_not_called()
        get_path_shas.assert_called_once_with(
            "https://github.com/example/site",
            "index.html",
            ref="f" * 40,
        )


class VisualCommitSelectionEndpointTests(SimpleTestCase):
    def test_returns_selected_shas(self):
        selected = [f"{index:040x}" for index in range(10)]
        with patch(
            "git_gallery_app.views.select_visual_commits",
            return_value=selected,
        ):
            response = APIClient().post(
                reverse("select-visual-commits"),
                {"url": "https://github.com/example/site"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"selected_shas": selected})

    def test_passes_page_path_to_visual_selection(self):
        selected = [f"{index:040x}" for index in range(10)]
        with patch(
            "git_gallery_app.views.select_visual_commits",
            return_value=selected,
        ) as select_commits:
            response = APIClient().post(
                reverse("select-visual-commits"),
                {
                    "url": "https://github.com/example/site",
                    "page_path": "pages/about.html",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        select_commits.assert_called_once_with(
            "https://github.com/example/site",
            page_path="pages/about.html",
        )

    def test_surfaces_ai_selection_failures(self):
        with patch(
            "git_gallery_app.views.select_visual_commits",
            side_effect=ComparisonRequestError("configuration_missing", "AI is unavailable."),
        ):
            response = APIClient().post(
                reverse("select-visual-commits"),
                {"url": "https://github.com/example/site"},
                format="json",
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error"], "AI is unavailable.")

    def test_page_commits_endpoint_returns_matching_shas(self):
        shas = {f"{index:040x}" for index in range(3)}
        with patch(
            "git_gallery_app.views.get_page_change_shas",
            return_value=shas,
        ) as get_page_shas:
            response = APIClient().post(
                reverse("get-page-commits"),
                {
                    "url": "https://github.com/example/site",
                    "page_path": "pages/about.html",
                    "ref": "f" * 40,
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"commit_shas": sorted(shas)})
        get_page_shas.assert_called_once_with(
            "https://github.com/example/site",
            "pages/about.html",
            ref="f" * 40,
        )


@override_settings(OPENAI_API_KEY="test-key", OPENAI_MODEL="test-model")
class VisualCommitLlmTests(SimpleTestCase):
    def test_sends_change_context_and_parses_strict_selection_schema(self):
        selected_shas = [f"{index:040x}" for index in range(10)]
        response = SimpleNamespace(
            status="completed",
            output=[],
            output_text=json.dumps({"selected_shas": selected_shas}),
        )
        with patch("git_gallery_app.services.llm.OpenAI") as openai:
            client = openai.return_value.__enter__.return_value
            client.responses.create.return_value = response

            result = llm.request_visual_commit_selection([
                {"sha": "a" * 40, "message": "Update header", "changes": {"files_changed": 1}},
            ])

        self.assertEqual(result.selected_shas, selected_shas)
        request = client.responses.create.call_args.kwargs
        self.assertEqual(request["model"], "test-model")
        self.assertIn("visual impact", request["instructions"])
        self.assertEqual(request["text"]["format"]["type"], "json_schema")
        self.assertIs(request["text"]["format"]["strict"], True)
        self.assertIn("Update header", request["input"][0]["content"][0]["text"])

    def test_401_explains_backend_key_reload_and_environment_precedence(self):
        response = SimpleNamespace(
            status_code=401,
            request=SimpleNamespace(),
            headers={},
        )
        with patch("git_gallery_app.services.llm.OpenAI") as openai:
            client = openai.return_value.__enter__.return_value
            client.responses.create.side_effect = APIStatusError(
                "Unauthorized",
                response=response,
                body=None,
            )

            with self.assertRaises(ComparisonRequestError) as error:
                llm.request_visual_commit_selection([])

        self.assertEqual(error.exception.code, "openai_authentication")
        self.assertIn("restart the backend", str(error.exception))
