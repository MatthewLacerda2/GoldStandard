"""What a pull request owes `tools/regression.py`, read from what it closes. Pure.

A test is owed for every issue it closes that is labelled `fix` ([`fixes`]),
unless its description says why none can, on a line of its own, in a few
words ([`excused`]). CI's `regression` job reads them, and so does the merge
queue (`tools/merge_queue/judge.py`), which waits for a `regression` run newer
than a `fix` label.

Only the standard library: `tools/regression.py` imports this as a script too.
"""

from __future__ import annotations

import re

FIX = "fix"
EXCEPTION = re.compile(
    r"^\s*[-*]?\s*\**no regression test on base\**\s*:(.*)$", re.IGNORECASE | re.MULTILINE
)
REASON_WORDS = 3


def excused(body: str) -> str | None:
    """The reason the description gives for owing no regression test."""
    for reason in EXCEPTION.findall(body or ""):
        if len(re.findall(r"[A-Za-z0-9]{2,}", reason)) >= REASON_WORDS:
            return reason.strip(" *")
    return None


def fixes(issues: dict[int, dict]) -> list[int]:
    """The issues labelled `fix`, from GitHub's REST answers (a pull request's
    number answers too, and is never a fix)."""
    return sorted(
        n
        for n, issue in issues.items()
        if "pull_request" not in issue
        and FIX in [label.get("name") for label in issue.get("labels") or []]
    )
