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
