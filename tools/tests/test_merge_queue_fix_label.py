"""`fix` put on an issue after CI ran (`judge.relabelled`): it happens on no
head, so the queue waits for a `regression` run newer than the label, and hands
the pull request back when none comes."""

from __future__ import annotations

import contextlib
import io
import unittest
from datetime import UTC, datetime, timedelta

from tools.merge_queue import judge
from tools.tests.queue_world import FakeClone, FakeHub, check_run, make_queue
from tools.tests.queue_world import pull_request as pr

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
FIX = {"number": 12, "state": "open", "labels": [{"name": "fix"}]}


def stamp(minutes_ago: float) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def regression(run_id: int, started: str) -> dict:
    return {**check_run(name="regression", run_id=run_id), "started_at": started}


class Relabelled(unittest.TestCase):
    def answer(self, labelled_ago: float | None, started_ago: float) -> str | None:
        labelled = {12: None if labelled_ago is None else stamp(labelled_ago)}
        found = judge.relabelled(labelled, [regression(1, stamp(started_ago))], NOW)
        return found and found[0]

    def test_a_label_older_than_the_run_was_judged(self) -> None:
        self.assertIsNone(self.answer(30, 20))
        self.assertIsNone(self.answer(None, 20))

    def test_a_label_newer_than_the_run_waits_for_its_re_run(self) -> None:
        self.assertEqual(self.answer(2, 20), judge.PENDING)

    def test_a_re_run_that_never_comes_is_handed_back(self) -> None:
        self.assertEqual(self.answer(15, 20), judge.HANDED)

    def test_the_newest_run_decides(self) -> None:
        runs = [regression(1, stamp(20)), regression(9, stamp(1))]
        self.assertIsNone(judge.relabelled({12: stamp(2)}, runs, NOW))


class Queue(unittest.TestCase):
    def setUp(self) -> None:
        self.hub, self.clone = FakeHub(), FakeClone()
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.pull = pr(1, body="Closes #12")
        self.hub.pulls[1], self.hub.issues[12] = self.pull, FIX

    def ran(self, started: datetime) -> None:
        when = started.isoformat()
        self.hub.runs[self.pull["head"]] = [
            {**check_run(name="regression", run_id=1), "started_at": when},
            check_run(run_id=2),
        ]

    def test_fix_put_on_the_issue_after_ci_ran_does_not_merge_on_the_old_verdict(self) -> None:
        now = datetime.now(UTC)
        self.ran(now - timedelta(minutes=20))
        self.hub.labelled[12] = (now - timedelta(minutes=1)).isoformat()
        queue = make_queue(self.hub, self.clone)
        self.assertFalse(queue.sweep([self.pull]))
        self.assertEqual(self.hub.merges, [])
        self.assertIn(1, queue.in_line)
        self.ran(now)  # the re-run `regression-rejudge.yml` asked for
        self.assertTrue(queue.sweep([self.pull]))
        self.assertEqual(self.hub.merges, [1])

    def test_fix_put_on_before_ci_ran_merges(self) -> None:
        now = datetime.now(UTC)
        self.ran(now - timedelta(minutes=5))
        self.hub.labelled[12] = (now - timedelta(days=1)).isoformat()
        self.assertTrue(make_queue(self.hub, self.clone).sweep([self.pull]))


if __name__ == "__main__":
    unittest.main()
