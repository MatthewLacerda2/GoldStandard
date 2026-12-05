"""`tools/regression_rejudge.py`: what changes with no push gets its
`regression` job re-run, once the head's CI run has finished."""

from __future__ import annotations

import contextlib
import io
import unittest
from unittest import mock

from tools import regression_rejudge
from tools.regression_rejudge import Refused, closing_it, rejudge
from tools.tests.queue_world import check_run
from tools.tests.queue_world import pull_request as pr


def regression(run_id: int, workflow_run: int = 100) -> dict:
    found = check_run(run_id=run_id, name="regression")
    url = f"https://github.com/o/r/actions/runs/{workflow_run}/job/{run_id}"
    return {**found, "details_url": url, "html_url": url}


class Hub:
    """GitHub as the tool asks it: pull requests, check runs, run statuses."""

    def __init__(self) -> None:
        self.repo = "o/r"
        self.pulls: dict[int, dict] = {}
        self.runs: dict[str, list[dict]] = {}
        self.statuses: list[str] = ["completed"]  # each ask takes the next; the last stays
        self.messages: dict[int, list[str]] = {}
        self.refusal: str | None = None
        self.rerun: list[int] = []

    def pull(self, number):
        return self.pulls[number]

    def check_runs(self, sha):
        return self.runs.get(sha, [])

    def run_status(self, run):
        return self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]

    def rerun_job(self, job):
        if self.refusal:
            return self.refusal
        self.rerun.append(job)
        return None

    def open_pulls(self, base):
        return [p for p in self.pulls.values() if p["base"] == base]

    def commit_messages(self, number):
        return self.messages.get(number, [])


class Rejudge(unittest.TestCase):
    def setUp(self) -> None:
        self.hub = Hub()
        self.pull = pr(1, body="Closes #12")
        self.hub.pulls[1] = self.pull
        self.hub.runs[self.pull["head"]] = [regression(3), regression(9), check_run(run_id=10)]
        self.slept: list[float] = []

    def judge(self, clock=lambda: 0.0) -> str:
        return rejudge(self.hub, 1, sleep=self.slept.append, clock=clock)

    def test_an_edit_re_runs_the_newest_regression_job_of_the_head(self) -> None:
        # Without it, `Closes #12` written after CI went green leaves the old verdict.
        self.assertIn("re-ran #1's `regression` job", self.judge())
        self.assertEqual(self.hub.rerun, [9])

    def test_a_run_still_going_is_waited_for_first(self) -> None:
        # GitHub re-runs a job only once its whole run has finished, and a run
        # going during the edit may have read what it closes before it.
        self.hub.statuses = ["in_progress", "queued", "completed"]
        self.judge()
        self.assertEqual((len(self.slept), self.hub.rerun), (2, [9]))

    def test_the_head_as_it_is_after_the_wait_is_the_one_re_run(self) -> None:
        self.hub.statuses = ["in_progress", "completed"]
        moved = {**self.pull, "head": "b" * 40}
        self.hub.runs[moved["head"]] = [regression(20, workflow_run=200)]
        with mock.patch.object(self.hub, "pull", side_effect=[self.pull, moved]):
            self.judge()
        self.assertEqual(self.hub.rerun, [20])

    def test_a_run_that_never_finishes_is_refused_in_time(self) -> None:
        self.hub.statuses = ["in_progress"]
        ticks = iter(range(0, 10**6, 60))
        with self.assertRaises(Refused):
            self.judge(clock=lambda: float(next(ticks)))
        self.assertEqual(self.hub.rerun, [])

    def test_nothing_to_re_run_on_a_draft_or_before_any_run(self) -> None:
        self.hub.pulls[1] = {**self.pull, "draft": True}
        self.assertIn("a draft", self.judge())
        self.hub.pulls[1], self.hub.runs = self.pull, {}
        self.assertIn("no `regression` run", self.judge())
        self.assertEqual(self.hub.rerun, [])

    def test_a_refused_re_run_fails_naming_the_job(self) -> None:
        # A fork's read-only token: the job fails, and the queue reads it as red.
        self.hub.refusal = "HTTP 403: Resource not accessible by integration"
        with self.assertRaises(Refused) as refused:
            self.judge()
        self.assertIn("actions/runs/100/job/9", str(refused.exception))

    def test_a_refusal_after_github_took_the_re_run_is_not_a_failure(self) -> None:
        # The POST is retried in transit, and a retry of one it took is refused.
        def taken_then_refused(job: int) -> str:
            self.hub.runs[self.pull["head"]].append(regression(11))
            return "HTTP 403: This workflow is already running"

        self.hub.rerun_job = taken_then_refused
        self.assertIn("re-ran", self.judge())


class FixPutOnAnIssue(unittest.TestCase):
    def test_every_open_pull_request_that_closes_it_is_found(self) -> None:
        # By its description, its title, or a commit message: what `regression` reads.
        hub = Hub()
        hub.pulls = {
            1: pr(1, body="Closes #12"),
            2: pr(2, title="Fix #12: it broke"),
            3: pr(3),
            4: pr(4, body="refs #12"),
            5: pr(5, body="Closes #12", base="release"),
        }
        hub.messages[3] = ["Fixes #12"]
        self.assertEqual(closing_it(hub, 12), [1, 2, 3])

    def test_the_issue_path_re_runs_each_of_them(self) -> None:
        hub = Hub()
        hub.pulls = {1: pr(1, body="Closes #12"), 2: pr(2)}
        hub.runs = {hub.pulls[1]["head"]: [regression(9)], hub.pulls[2]["head"]: [regression(4)]}
        with (
            mock.patch.object(regression_rejudge.github, "GitHub", return_value=hub),
            mock.patch.dict("os.environ", {"GITHUB_REPOSITORY": "o/r"}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(regression_rejudge.main(["--issue", "12"]), 0)
        self.assertEqual(hub.rerun, [9])


if __name__ == "__main__":
    unittest.main()
