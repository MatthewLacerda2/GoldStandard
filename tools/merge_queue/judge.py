"""Where one pull request stands: the questions the queue and `make mergeable` ask.

[`Judge.assess`] asks them in the order a fix is cheapest to make, so a
hand-back names the first thing to do:

1. **open, ready, into `main`**;
2. **what it closes may be closed** (`closing.py`), a description edit away;
3. **the review lane** (`review.py`): a pull request that hits a trigger
   (`tools/review_triggers.py`) has an `Independent review` record for its head;
4. **no conflict with `main`**: a conflicting branch gets no CI run at all, so
   this comes before CI. The queue then rebases it (`queue.Queue.rebase`);
5. **CI passed on the head** (`checks.head`), and its `regression` verdict
   answers for what the merge closes now (`owed.py`): one that does not is
   re-run, and waited on like any pending check;
6. **`main` is not red**, or the branch carries the fix (`main_gate.py`).

It decides and says nothing: the queue speaks. The one thing it does is ask
GitHub to re-run a stale `regression` job, which a dry run only says it would.
"""

from __future__ import annotations

from datetime import UTC, datetime

from tools import regression_owed, review_triggers
from tools.merge_queue import checks, closing, github, owed, repo, review, talk
from tools.merge_queue.main_gate import MainGate

DRAFT, HANDED, CONFLICT, PENDING, HELD, GREEN = (
    "draft",
    "handed back",
    "conflict",
    "pending",
    "held",
    "green",
)


class Judge:
    def __init__(self, hub: github.GitHub, clone: repo.Clone, gate: MainGate) -> None:
        self.hub, self.clone, self.gate = hub, clone, gate
        self.labels: dict[int, list[str]] = {}  # the pull request's and its issues'
        self.reviewed: set[str] = set()  # heads whose review record was found
        self.commits: dict[str, list[str]] = {}  # each head's commit messages
        self.readings: dict[int, str] = {}  # what each closes, as `regression` reads it
        self.said: dict[int, str] = {}  # what each finished `regression` run recorded

    def closing(self, pull: dict) -> list[str]:
        """Why what it closes may not be closed; empty when it may. Keeps the
        labels of the pull request and of the issues it closes, for the order."""
        repo_name = self.hub.repo
        numbers, in_commits = closing.closed(
            pull, self.hub.merge_settings(), self.messages(pull), repo_name
        )
        owing = closing.owing(pull, self.messages(pull), repo_name)
        read = {number: self.hub.issue(number) for number in sorted({*numbers, *owing})}
        closed = {number: read[number] for number in numbers}
        self.labels[pull["number"]] = [
            *pull.get("labels", []),
            *(label for item in closed.values() for label in closing.labels(item)),
        ]
        fixed = regression_owed.fixes({number: read[number] for number in owing})
        self.readings[pull["number"]] = regression_owed.reading(fixed, pull["body"])
        refused = closing.refusal(closed, in_commits)
        if refused or not self.named_for_an_issue(pull["branch"]):
            return refused
        return closing.unnamed(pull["branch"], pull["body"], repo_name)

    def named_for_an_issue(self, branch: str) -> bool:
        """Whether the branch's leading number is an existing issue's: `fix/404-page`
        names no issue when there is no issue #404."""
        number = closing.issue_of(branch)
        if number is None:
            return False
        try:
            return "pull_request" not in self.hub.issue(number)
        except talk.Refused:  # a 404: no such issue
            return False

    def messages(self, pull: dict) -> list[str]:
        """The branch's commit messages, asked once per head."""
        if pull["head"] not in self.commits:
            self.commits[pull["head"]] = self.hub.commit_messages(pull["number"])
        return self.commits[pull["head"]]

    def triggers(self, pull: dict) -> list[str]:
        head = pull["head"]
        paths = self.clone.changed(head)
        queries = review_triggers.querying(self.clone.backend_diff(head))
        gates = [
            path
            for path, moved in review_triggers.GATED.items()
            if path in paths and moved(*self.clone.sides(head, path))
        ]
        listed = self.clone.file(repo.UPSTREAM, review_triggers.SENSITIVE)
        guarded = review_triggers.sensitive(listed)
        labels = self.labels.get(pull["number"], pull.get("labels", []))
        additions = pull.get("additions", 0)
        return review_triggers.hits(paths, additions, labels, queries, gates, guarded)

    def review(self, pull: dict) -> list[str]:
        """Why its review lane is not satisfied; empty when it is (or it has none)."""
        head = pull["head"]
        if head in self.reviewed:
            return []
        hits = self.triggers(pull)
        if not hits:
            return []
        coders = {pull.get("author", ""), *pull.get("assignees", [])} - {""}
        named = review.records(self.hub.comments(pull["number"]), coders)
        ok, why = review.verdict(named, head, lambda sha: self.clone.covers(sha, head))
        if ok:
            self.reviewed.add(head)
            return []
        return [*why, *(f"trigger: {hit}" for hit in hits)]

    def regression_verdict(
        self, pull: dict, runs: list[dict], red: bool
    ) -> tuple[str, list[str]] | None:
        """`None` when the head's `regression` verdict answers for what it
        closes now (`owed.stands`); else PENDING or HANDED, and why. A stale
        verdict is re-run once per reading (a dry run says it would)."""
        head, found = pull["head"], checks.mine(owed.JOB, runs)
        newest = found[-1] if found else {}
        said = self.said.get(newest.get("id"))
        if newest.get("status") == "completed" and said is None:
            # Kept only once found: the notice may land a moment after the run.
            said = owed.recorded(self.hub.annotations(newest["id"]))
            if said is not None:
                self.said[newest["id"]] = said
        now = self.readings.get(pull["number"], owed.NOTHING)
        memory = self.gate.memory.asked
        asked = owed.Asked.kept(memory.get(str(pull["number"])), head)
        answer = owed.stands(now, found, said, asked, red, datetime.now(UTC))
        if answer is None:
            return None
        action, lines = answer
        if action == owed.HAND:
            return HANDED, lines
        if action == owed.RERUN and self.gate.dry:
            return PENDING, [*lines, "The queue would re-run the `regression` job and wait for it."]
        if action == owed.RERUN:
            refused = self.hub.rerun_job(newest["id"])
            if refused:
                return HANDED, [*lines, f"The `regression` job could not be re-run: {refused}"]
            memory[str(pull["number"])] = {"head": head, "reading": now, "run": newest["id"]}
            lines = [*lines, "Re-ran the `regression` job; waiting for it."]
        return PENDING, lines

    def assess(self, pull: dict, waited: float) -> tuple[str, list[str]]:
        """Where it stands: DRAFT, HANDED, CONFLICT, PENDING, HELD or GREEN, and why.

        `waited` is how long the queue has watched this head, in seconds.
        """
        if pull["state"] != "open":
            return HANDED, [f"it is {pull['state']}."]
        if pull["draft"]:
            return DRAFT, ["it is a draft; the queue takes it once it is ready."]
        if pull["base"] != repo.BASE:
            return HANDED, [f"it targets `{pull['base']}`, not `{repo.BASE}`."]
        refused = self.closing(pull) or self.review(pull)
        if refused:
            return HANDED, refused
        clash = self.clone.conflicts(self.clone.main, pull["head"])
        if clash is not None or pull.get("mergeable") is False:
            where = ", ".join(f"`{p}`" for p in clash or []) or "files only GitHub sees"
            return CONFLICT, [f"it conflicts with `{repo.BASE}` in {where}."]
        runs = self.hub.check_runs(pull["head"])
        result = checks.head(self.gate.required, runs, waited)
        if result.state in (checks.RED, checks.GREEN):
            stale = self.regression_verdict(pull, runs, result.state == checks.RED)
            if stale:
                return stale
        if result.state in (checks.RED, checks.NO_RUN):
            return HANDED, result.lines
        if result.state == checks.PENDING:
            return PENDING, result.lines
        held = self.gate.holds(pull["head"], runs)
        return (HELD, held) if held else (GREEN, result.lines)
