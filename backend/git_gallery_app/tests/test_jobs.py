from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.test import TransactionTestCase
from django.utils import timezone

from ..models import Capture, Commit, Job, Project, RepositorySnapshot
from ..services.llm import ComparisonRequestError
from ..services.jobs import (
    claim_next_job,
    create_job,
    recover_job,
    recover_stale_jobs,
)
from ..services.worker import process_job

class JobTests(TransactionTestCase):
    def setUp(self):
        project = Project.objects.create(
            name="Test project",
            repository_url="https://github.com/example/demo",
        )

        # Eleven distinct, synthetic commit SHAs.
        self.shas = [f"{number:040x}" for number in range(1, 12)]

        self.snapshot = RepositorySnapshot.objects.create(
            project=project,
            repository_url=project.repository_url,
            default_branch="main",
            head_sha=self.shas[-1],
            commits=[
                Commit(
                    sha=sha,
                    message=f"Commit {position}",
                    author_name="Test Author",
                    committed_at=timezone.now(),
                    position=position,
                )
                for position, sha in enumerate(self.shas)
            ],
            available_pages=["index.html", "about.html"],
            default_page="index.html",
        )

        # Use the snapshot as loaded from MongoDB.
        self.snapshot.refresh_from_db()

##########
# Tests for the create_job function

    def test_saves_job_in_history_order(self):
        job = create_job(
            self.snapshot,
            "about.html",
            [self.shas[8], self.shas[2], self.shas[5]],
        )

        saved_job = Job.objects.get(pk=job.pk)

        self.assertEqual(saved_job.repo_snapshot_id, self.snapshot.pk)
        self.assertEqual(saved_job.page_path, "about.html")
        self.assertEqual(saved_job.status, Job.Status.QUEUED)

        self.assertEqual(
            [capture.commit_sha for capture in saved_job.captures],
            [self.shas[2], self.shas[5], self.shas[8]],
        )

        self.assertEqual(
            [capture.position for capture in saved_job.captures],
            [0, 1, 2],
        )

        for capture in saved_job.captures:
            self.assertEqual(capture.status, Capture.Status.PENDING)

    def test_accepts_one_and_ten_commits(self):
        for count in [1, 10]:
            with self.subTest(count=count):
                job = create_job(
                    self.snapshot,
                    "index.html",
                    self.shas[:count],
                )

                saved_job = Job.objects.get(pk=job.pk)
                self.assertEqual(len(saved_job.captures), count)

    def test_create_job_persists_ai_decision_before_captures_are_selected(self):
        job = create_job(
            self.snapshot,
            "index.html",
            auto_select_commits=True,
        )

        saved_job = Job.objects.get(pk=job.pk)
        self.assertTrue(saved_job.auto_select_commits)
        self.assertEqual(saved_job.captures, [])
        self.assertEqual(saved_job.status, Job.Status.QUEUED)

    def test_invalid_selections_do_not_create_jobs(self):
        cases = [
            ("missing page", "missing.html", [self.shas[0]]),
            ("no commits", "index.html", []),
            ("too many commits", "index.html", self.shas),
            ("duplicate commits", "index.html", [self.shas[0]] * 2),
            ("unknown commit", "index.html", ["f" * 40]),
        ]

        for label, page_path, commit_shas in cases:
            with self.subTest(case=label):
                with self.assertRaises(ValueError):
                    create_job(self.snapshot, page_path, commit_shas)

                self.assertEqual(Job.objects.count(), 0)

##########
# Tests for the claim_next_job function (Still Inside Job Tests to reuse setup)

    def test_claim_returns_none_when_queue_is_empty(self):
        self.assertIsNone(claim_next_job())

    def test_claim_marks_job_as_processing(self):
        job = create_job(
            self.snapshot,
            "index.html",
            [self.shas[0]],
        )

        claimed = claim_next_job()

        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.pk, job.pk)
        self.assertEqual(claimed.status, Job.Status.PROCESSING)
        self.assertIsNotNone(claimed.started_at)

        # Verify the change was saved.
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.PROCESSING)
        self.assertEqual(job.started_at, claimed.started_at)

        # Claiming the job hasn't started individual captures yet.
        self.assertEqual(
            job.captures[0].status,
            Capture.Status.PENDING,
        )

        # The claimed job is no longer available.
        self.assertIsNone(claim_next_job())

    def test_claim_chooses_oldest_queued_job(self):
        newer = create_job(
            self.snapshot,
            "index.html",
            [self.shas[0]],
        )

        older = create_job(
            self.snapshot,
            "about.html",
            [self.shas[1]],
        )

        # Make the second-created record older deliberately.
        Job.objects.filter(pk=older.pk).update(
            created_at=timezone.now() - timedelta(days=1),
        )

        self.assertEqual(claim_next_job().pk, older.pk)
        self.assertEqual(claim_next_job().pk, newer.pk)
        self.assertIsNone(claim_next_job())

    def test_claim_ignores_nonqueued_jobs(self):
        statuses = [
            Job.Status.PROCESSING,
            Job.Status.COMPLETE,
            Job.Status.PARTIALLY_COMPLETE,
            Job.Status.FAILED,
        ]

        for status in statuses:
            job = create_job(
                self.snapshot,
                "index.html",
                [self.shas[0]],
            )

            Job.objects.filter(pk=job.pk).update(status=status)

        self.assertIsNone(claim_next_job())
########
# Tests for processing
    def test_processing_records_capture_outcomes(self):
        cases = [
            (
                "all succeed",
                [{"ok": True}, {"ok": True}],
                Job.Status.COMPLETE,
                [Capture.Status.COMPLETE, Capture.Status.COMPLETE],
            ),
            (
                "first fails but second succeeds",
                [{"ok": False, "error": "Page missing"}, {"ok": True}],
                Job.Status.PARTIALLY_COMPLETE,
                [Capture.Status.FAILED, Capture.Status.COMPLETE],
            ),
            (
                "all fail",
                [
                    {"ok": False, "error": "Page missing"},
                    {"ok": False, "error": "Timeout"},
                ],
                Job.Status.FAILED,
                [Capture.Status.FAILED, Capture.Status.FAILED],
            ),
        ]

        for label, outcomes, expected_job_status, expected_capture_statuses in cases:
            with self.subTest(case=label):
                created_job = create_job(
                    self.snapshot,
                    "index.html",
                    self.shas[:2],
                )
                claimed_job = claim_next_job()

                fake_capture = Mock(side_effect=outcomes)

                process_job(claimed_job, fake_capture)

                saved_job = Job.objects.get(pk=created_job.pk)

                self.assertEqual(saved_job.status, expected_job_status)
                self.assertIsNotNone(saved_job.completed_at)
                self.assertEqual(fake_capture.call_count, 2)

                self.assertEqual(
                    [capture.status for capture in saved_job.captures],
                    expected_capture_statuses,
                )

                for capture, outcome in zip(saved_job.captures, outcomes):
                    self.assertIsNotNone(capture.completed_at)

                    if outcome["ok"]:
                        expected_path = (
                            f"{created_job.pk}/"
                            f"{capture.position:02d}-{capture.commit_sha[:7]}.png"
                        )
                        self.assertEqual(capture.screenshot_path, expected_path)
                        self.assertEqual(capture.error_message, "")
                    else:
                        self.assertEqual(capture.error_message, outcome["error"])
                        self.assertEqual(capture.screenshot_path, "")

    @patch("git_gallery_app.services.worker.select_visual_commits")
    def test_ai_selection_is_persisted_before_capture_processing(self, select_commits):
        created_job = create_job(
            self.snapshot,
            "index.html",
            auto_select_commits=True,
        )
        select_commits.return_value = [self.shas[8], self.shas[2]]
        claimed_job = claim_next_job()
        observed_captures = []

        def capture_version(_spec):
            persisted = Job.objects.get(pk=created_job.pk)
            observed_captures.append([capture.commit_sha for capture in persisted.captures])
            return {"ok": True}

        process_job(claimed_job, capture_version)

        saved_job = Job.objects.get(pk=created_job.pk)
        self.assertEqual(
            [capture.commit_sha for capture in saved_job.captures],
            [self.shas[2], self.shas[8]],
        )
        self.assertEqual(observed_captures, [[self.shas[2], self.shas[8]]] * 2)
        select_commits.assert_called_once()
        selection_request = select_commits.call_args.kwargs
        self.assertEqual(selection_request["page_path"], "index.html")
        self.assertEqual(selection_request["ref"], self.snapshot.head_sha)
        self.assertEqual(
            [commit["sha"] for commit in selection_request["history"]],
            self.shas,
        )
        self.assertEqual(saved_job.status, Job.Status.COMPLETE)

    @patch(
        "git_gallery_app.services.worker.select_visual_commits",
        side_effect=ComparisonRequestError("openai_authentication", "AI key is invalid."),
    )
    def test_ai_selection_failure_fails_the_job_before_capture(self, _select_commits):
        created_job = create_job(
            self.snapshot,
            "index.html",
            auto_select_commits=True,
        )
        claimed_job = claim_next_job()
        capture_version = Mock()

        process_job(claimed_job, capture_version)

        saved_job = Job.objects.get(pk=created_job.pk)
        self.assertEqual(saved_job.status, Job.Status.FAILED)
        self.assertEqual(saved_job.error_message, "AI key is invalid.")
        self.assertEqual(saved_job.captures, [])
        capture_version.assert_not_called()

    def test_ai_selection_reports_github_rate_limit_failures(self):
        created_job = create_job(
            self.snapshot,
            "index.html",
            auto_select_commits=True,
        )
        response = requests.Response()
        response.status_code = 403
        response.headers["X-RateLimit-Remaining"] = "0"
        claimed_job = claim_next_job()

        with patch(
            "git_gallery_app.services.worker.select_visual_commits",
            side_effect=requests.HTTPError(response=response),
        ):
            process_job(claimed_job, Mock())

        saved_job = Job.objects.get(pk=created_job.pk)
        self.assertEqual(saved_job.status, Job.Status.FAILED)
        self.assertIn("rate limit", saved_job.error_message.lower())
        self.assertEqual(saved_job.captures, [])

    def test_ai_selection_reports_ssl_failures(self):
        created_job = create_job(
            self.snapshot,
            "index.html",
            auto_select_commits=True,
        )
        claimed_job = claim_next_job()

        with patch(
            "git_gallery_app.services.worker.select_visual_commits",
            side_effect=requests.exceptions.SSLError("unexpected TLS EOF"),
        ):
            process_job(claimed_job, Mock())

        saved_job = Job.objects.get(pk=created_job.pk)
        self.assertEqual(saved_job.status, Job.Status.FAILED)
        self.assertIn("secure HTTPS", saved_job.error_message)
        self.assertEqual(saved_job.captures, [])


    def test_recovery_respects_a_new_heartbeat(self):
        for heartbeat_changes in (False, True):
            with self.subTest(heartbeat_changes=heartbeat_changes):
                job = create_job(
                    self.snapshot,
                    "index.html",
                    self.shas[:1],
                )

                stale_time = timezone.now() - timedelta(minutes=10)
                Job.objects.filter(pk=job.pk).update(
                    status=Job.Status.PROCESSING,
                    started_at=stale_time,
                    heartbeat_at=stale_time,
                    attempts=1,
                )

                def decide_recovery(stale_job, now):
                    if heartbeat_changes:
                        Job.objects.filter(pk=stale_job.pk).update(
                            heartbeat_at=now,
                        )
                    recover_job(stale_job, now)

                with patch(
                    "git_gallery_app.services.jobs.recover_job",
                    side_effect=decide_recovery,
                ):
                    result = recover_stale_jobs()

                job.refresh_from_db()

                if heartbeat_changes:
                    self.assertEqual(result, (0, 0))
                    self.assertEqual(job.status, Job.Status.PROCESSING)
                    self.assertGreater(job.heartbeat_at, stale_time)
                else:
                    self.assertEqual(result, (1, 0))
                    self.assertEqual(job.status, Job.Status.QUEUED)