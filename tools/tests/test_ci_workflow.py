"""`.github/workflows/ci.yml` keeps the promises `CI ok` rests on.

The ruleset on `main` requires `CI ok` alone, so what it vouches for is
whatever its `needs:` lists: a job missing there runs, can fail, and `main`
still takes the merge. And a required check that never reports leaves a pull
request pending forever, so the workflow must run for every ready pull
request. Read line by line (no YAML parser in the standard library), which
holds as long as the file keeps the two-space layout it has.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tools.ci_paths import LAYERS, decide
from tools.merge_queue import owed
from tools.regression import OUTPUTS

GITHUB = Path(__file__).resolve().parents[2] / ".github"
WORKFLOW = GITHUB / "workflows" / "ci.yml"
RULESET = GITHUB / "rulesets" / "main.json"
OK_JOB = "ok"
# Runs after `CI ok` fails, so `CI ok` cannot need it.
DRAFT_JOB = "draft-on-red"


def jobs(text: str) -> dict[str, str]:
    """Each job's id and the text of its block, in the file's order."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z_][\w-]*):\n", body, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


class CiOk(unittest.TestCase):
    def setUp(self) -> None:
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.jobs = jobs(self.text)

    def test_ci_ok_needs_every_other_job(self) -> None:
        self.assertIn(OK_JOB, self.jobs, "ci.yml has no `ok` job")
        block = self.jobs[OK_JOB]
        needs = re.search(r"^    needs: \[(.*)\]$", block, flags=re.MULTILINE)
        self.assertIsNotNone(needs, "`CI ok` must list its needs as [a, b]")
        listed = {name.strip() for name in needs.group(1).split(",")}
        after = {name for name, text in self.jobs.items() if f"    needs: [{OK_JOB}]" in text}
        self.assertEqual(after, {DRAFT_JOB}, "only the draft-back job may run after `CI ok`")
        self.assertEqual(listed, set(self.jobs) - {OK_JOB} - after)

    def test_the_ruleset_requires_ci_ok_by_its_name(self) -> None:
        # Renaming the job, or the context in the ruleset, unguards `main`.
        name = re.search(r"^    name: (.+)$", self.jobs[OK_JOB], flags=re.MULTILINE)
        rules = json.loads(RULESET.read_text(encoding="utf-8"))["rules"]
        contexts = [
            check["context"]
            for rule in rules
            if rule["type"] == "required_status_checks"
            for check in rule["parameters"]["required_status_checks"]
        ]
        self.assertIn(name.group(1), contexts)

    def test_the_ruleset_blocks_a_force_push_onto_main_and_its_deletion(self) -> None:
        # The lock `.claude/settings.json`'s deny rules cannot be: a pattern
        # does not see which branch a bare `git push --force-with-lease` moves.
        rules = json.loads(RULESET.read_text(encoding="utf-8"))["rules"]
        self.assertLessEqual({"non_fast_forward", "deletion"}, {rule["type"] for rule in rules})

    def test_ci_ok_reports_when_a_job_fails(self) -> None:
        # Without always() it is skipped after a failure, and GitHub reads a
        # skipped required check as a satisfied one.
        self.assertRegex(self.jobs[OK_JOB], r"\n    if: .*always\(\)")

    def test_each_layer_job_runs_on_its_own_answer(self) -> None:
        # A typo here skips the job forever, and `CI ok` reads skipped as fine.
        for layer in LAYERS:
            block = self.jobs[layer]
            self.assertIn("    needs: changes\n", block, layer)
            self.assertIn(f"    if: needs.changes.outputs.{layer} == 'true'\n", block)

    def test_the_diff_keeps_non_ascii_paths_readable(self) -> None:
        self.assertIn("git -c core.quotePath=false diff", self.jobs["changes"])

    def test_every_change_prints_what_the_workflow_reads(self) -> None:
        for key in decide([]):
            self.assertIn(f"steps.diff.outputs.{key}", self.jobs["changes"], key)

    def test_regression_runs_on_ready_pull_requests_only(self) -> None:
        # A push to `main` has no description to read; a draft checks nothing.
        condition = re.search(r"^    if: (.+)$", self.jobs["regression"], flags=re.MULTILINE)
        self.assertIn("github.event_name == 'pull_request'", condition.group(1))
        self.assertIn("!github.event.pull_request.draft", condition.group(1))

    def test_regression_reads_only_what_plan_writes(self) -> None:
        # A misspelt output is never `true`, so its step would never run.
        read = set(re.findall(r"steps\.plan\.outputs\.(\w+)", self.jobs["regression"]))
        self.assertTrue(read)
        self.assertLessEqual(read, set(OUTPUTS))

    def test_the_queue_finds_the_regression_job_by_its_name(self) -> None:
        # Its check run is named for the job: the queue reads its verdict by it.
        self.assertIn(owed.JOB.context, self.jobs)
        self.assertNotRegex(self.jobs[owed.JOB.context], r"(?m)^    name:")
        rules = json.loads(RULESET.read_text(encoding="utf-8"))["rules"]
        apps = {
            check.get("integration_id")
            for rule in rules
            if rule["type"] == "required_status_checks"
            for check in rule["parameters"]["required_status_checks"]
        }
        self.assertEqual(apps, {owed.JOB.app})

    def test_regression_runs_the_pull_requests_code_with_a_read_only_token(
        self,
    ) -> None:
        # `plan` runs the pull request's own Makefile and tools/regression.py
        # with the token; the step that runs its tests gets none.
        block = self.jobs["regression"]
        grants = re.search(r"\n    permissions:\n((?:      .*\n)+)", block).group(1).split()
        self.assertEqual(set(grants[1::2]), {"read"}, grants)
        steps = block.split("\n      - ")
        # Any token, under any name: `github.token`, or a secret.
        token = re.compile(r"^\s+[\w-]+: .*\b(?:github\.token|secrets\.)", re.MULTILINE)
        tokened = [step.splitlines()[0] for step in steps if token.search(step)]
        self.assertEqual(tokened, ["name: Does this pull request owe a regression test?"])

    def test_a_red_pull_request_goes_back_to_draft_only_when_ci_ok_failed(self) -> None:
        condition = re.search(r"^    if: (.+)$", self.jobs[DRAFT_JOB], flags=re.MULTILINE)
        for part in (
            "always()",
            "github.event_name == 'pull_request'",
            "needs.ok.result == 'failure'",
        ):
            self.assertIn(part, condition.group(1))

    def test_the_draft_back_job_runs_no_code_from_the_pull_request(self) -> None:
        # It holds a token that writes: no checkout, no action, only `gh`.
        block = self.jobs[DRAFT_JOB]
        self.assertIn("contents: write", block)
        self.assertNotRegex(block, r"(?m)^\s+(- )?uses:")
        self.assertNotIn("make ", block)


class EveryReadyPullRequestGetsARun(unittest.TestCase):
    def setUp(self) -> None:
        self.triggers = WORKFLOW.read_text(encoding="utf-8").split("\njobs:\n")[0]

    def test_no_path_filter(self) -> None:
        self.assertNotRegex(self.triggers, r"(?m)^\s+paths(-ignore)?:")

    def test_marking_a_draft_ready_starts_a_run(self) -> None:
        self.assertRegex(self.triggers, r"types: \[[^\]]*\bready_for_review\b")


if __name__ == "__main__":
    unittest.main()
