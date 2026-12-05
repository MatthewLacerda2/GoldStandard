"""Judge a fix's regression test again when what a pull request closes changes with no push.

CI's `regression` job (`tools/regression.py`) reads what a pull request closes
when it runs. That can change with no push, and so with no run: an edited
description or title, or `fix` put on an issue it closes. On each of those
events `.github/workflows/regression-rejudge.yml` runs this, from `main`'s
copy, and it re-runs the `regression` job of the head's CI run. GitHub re-runs
the jobs that need a re-run job, so `CI ok` is judged again with it:

    python3.14 -m tools.regression_rejudge --pr N      # its description or title changed
    python3.14 -m tools.regression_rejudge --issue N   # `fix` was put on issue N

`--issue` re-runs every open pull request into `main` that closes N by the
rule `regression` reads by (`closing.owing`). `make regression-rejudge` runs
the same, with your own `gh` login.

GitHub re-runs a job only once its whole run has finished, so a run still
going is waited for, for up to [`WAIT_SECONDS`]: the head as it is then is the
one re-run, since a push may have come before the edit. A head with no
`regression` run yet, or a draft, needs nothing: the run that comes reads what
it closes then. A re-run GitHub refuses fails this, naming the job to re-run
by hand.

The merge queue merges on `CI ok` alone (`merge_queue/checks.py`), waiting
while a job started after it on the head is still going, so it waits for this
workflow's job on an edit, and for the re-run. `fix` put on an issue happens
on no head; the queue waits there for a `regression` run newer than the label
(`merge_queue/judge.py`).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Callable

from tools.merge_queue import checks, closing, github, repo, talk
from tools.merge_queue.judge import REGRESSION

POLL_SECONDS, WAIT_SECONDS = 20, 45 * 60


class Refused(Exception):
    """GitHub would not re-run the job; the message says what to do."""


def rejudge(
    hub: github.GitHub,
    number: int,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> str:
    """Re-run the `regression` job of pull request `number`'s head, once its
    run has finished; what was done, in a line."""
    deadline = clock() + WAIT_SECONDS
    while True:
        pull = hub.pull(number)
        if pull["state"] != "open" or pull["draft"]:
            return (
                f"#{number} is {'a draft' if pull['draft'] else pull['state']}: nothing to re-run."
            )
        found = checks.mine(REGRESSION, hub.check_runs(pull["head"]))
        if not found:
            return f"#{number} has no `regression` run on its head yet: the one coming reads it."
        job = found[-1]
        run = github.run_id(job)
        if run is not None and hub.run_status(run) == "completed":
            break
        if clock() >= deadline:
            raise Refused(
                f"#{number}'s CI run did not finish in time: re-run `regression` by hand."
            )
        sleep(POLL_SECONDS)
    refused = hub.rerun_job(job["id"])
    # A POST retried in transit is refused when its first try was taken: a
    # newer `regression` run says it was.
    if refused and checks.mine(REGRESSION, hub.check_runs(pull["head"]))[-1]["id"] != job["id"]:
        refused = None
    if refused:
        raise Refused(
            f"GitHub refused to re-run #{number}'s `regression` job: {refused}\n"
            f"Re-run it from its page: {job.get('html_url')}"
        )
    return f"re-ran #{number}'s `regression` job (and `CI ok`, which needs it)."


def closing_it(hub: github.GitHub, issue: int) -> list[int]:
    """The open pull requests into `main` whose merge would close `issue`."""
    return [
        pull["number"]
        for pull in hub.open_pulls(repo.BASE)
        if issue in closing.owing(pull, hub.commit_messages(pull["number"]), hub.repo)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-run a pull request's `regression` job.")
    parser.add_argument(
        "--pr", type=int, help="the pull request whose description or title changed"
    )
    parser.add_argument("--issue", type=int, help="the issue `fix` was put on")
    args = parser.parse_args(argv)
    if not (args.pr or args.issue):
        parser.error("name --pr or --issue")
    name = os.environ.get("GITHUB_REPOSITORY") or github.owner_and_name(
        subprocess.run(
            ("git", "remote", "get-url", "origin"), capture_output=True, text=True, check=True
        ).stdout
    )
    hub = github.GitHub(name)
    failed = 0
    try:
        numbers = [args.pr] if args.pr else closing_it(hub, args.issue)
        if not numbers:
            print(f"no open pull request closes #{args.issue}: nothing to re-run.")
        for number in numbers:
            try:
                print(rejudge(hub, number), flush=True)
            except Refused as refused:
                print(f"Refused: {refused}", flush=True)
                failed = 1
    except (talk.Refused, talk.AuthFailed, talk.Unreachable) as unread:
        print(f"Refused: GitHub could not be read, so nothing was re-run.\n{unread}")
        return 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
