"""Which `independent-review` triggers a change hits: the one list of their paths.

The `independent-review` skill (*When*) says in words what sends a pull request
to the review before it merges; this file is that list as paths, and the merge
queue reads it (`tools/merge_queue/`): a pull request that hits a trigger merges
only with an `Independent review` comment for its head. So a trigger's paths
change here, and `tools/tests/test_review_triggers.py` fails while the skill's
*When* names a path no trigger here covers.

Patterns read as `tools/ci_paths.py` reads them: `*` stops at a `/`, `**` does
not. Beside the paths, three triggers look at more than a file's name:

- **database access** also counts any changed line of backend code outside the
  tests that builds or runs a statement ([`QUERY`]), wherever it lives;
- **CI and the gates** counts `frontend/package.json` only when a key the gates
  read changes ([`PACKAGE_GATES`]): a dependency bump is not a CI change;
- **refactor** is the `refactor` label (on the pull request or an issue it
  closes), or more than [`REFACTOR_LINES`] lines added.

What it cannot see (code moved across layers in a small diff, a query built in
a way [`QUERY`] does not name, a gate that starts reading a file not listed
here) is still the orchestrator's to catch reading the diff: this is the floor
under that judgement, not the whole of it.

Run on a branch it names the triggers and the effort the review runs at
([`level`]), asking git what the queue asks, so the two agree. Only a
`refactor` label is the queue's alone to know:

    python3.14 -m tools.review_triggers          # the commits of `HEAD`
    python3.14 -m tools.review_triggers <head>   # any commit, e.g. `FETCH_HEAD`

For paths not written yet (an issue's plan), it answers by path alone, with no
level:

    python3.14 -m tools.review_triggers --paths <path>...
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

from tools.ci_paths import counts

GATES = "CI and the gates"
TRIGGERS: dict[str, tuple[str, ...]] = {
    "database access": (
        "backend/repositories/**",
        "backend/models/**",
        "backend/core/database.py",
    ),
    # The Pydantic schemas and their hand-made frontend mirror, and the
    # contract file the backend build checks the app against.
    "the API contract": (
        "backend/schemas/**",
        "frontend/src/lib/schemas/**",
        "frontend/openapi.json",
    ),
    # The password and token code, the dependency that names the current user,
    # the login handler and the throttle in front of it, which side of that
    # dependency each router sits on, and how the frontend carries the token.
    "auth": (
        "backend/utils/security.py",
        "backend/api/deps.py",
        "backend/api/v1/auth.py",
        "backend/core/rate_limiter.py",
        "backend/api/endpoints.py",
        "frontend/src/lib/api/client.ts",
    ),
    # The workflows, the protection on `main`, the task runner, the repository
    # tools (`make tools` is a gate, and the CI path list lives there), the
    # hooks, and the lint and test config each layer's gates run.
    GATES: (
        ".github/workflows/**",
        ".github/rulesets/**",
        "Makefile",
        "make/**",
        # The merge drivers the queue's own rebase runs.
        ".gitattributes",
        "tools/**",
        ".githooks/**",
        "backend/tools/**",
        "backend/pyproject.toml",
        "backend/pytest.ini",
        "backend/conftest.py",
        "backend/tests/conftest.py",
        "frontend/eslint-rules/**",
        "frontend/eslint.config.*",
        "frontend/knip.*",
        "frontend/**/tsconfig*.json",
        # The scripts the frontend gates run (the API contract check, its
        # baseline among them).
        "frontend/scripts/**",
        "frontend/vite.config.*",
        "frontend/vitest.config.*",
        "frontend/.prettierrc*",
        "frontend/.prettierignore",
        "frontend/bunfig.toml",
        "frontend/.husky/**",
    ),
}

REFACTOR_LINES = 1000
REFACTOR_LABEL = "refactor"

# `frontend/package.json` holds the gates' scripts and the Bun version CI
# installs beside the dependencies: only these keys make it a CI change.
PACKAGE = "frontend/package.json"
PACKAGE_GATES = ("scripts", "packageManager")

# A changed line that builds or runs a statement. Bare calls only for the
# statement builders (`x.update(…)` on a dict is not `update(…)`).
QUERY = re.compile(
    r"(?<![.\w])(select|insert|update|delete|text|union_all|exists)\("
    r"|\.(execute|scalars?|where|filter|filter_by|returning|on_conflict_do_\w+|query)\("
    r"|\bsession\.(get|add|add_all|delete|merge|flush|refresh)\("
)
BACKEND_TESTS = "backend/tests/"


def querying(diff: str) -> list[str]:
    """The backend files (tests aside) whose changed lines build or run a query.

    `diff` is a unified diff (`git diff -U0`); added and removed lines both count.
    """
    found: list[str] = []
    path = ""
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            path = line.rsplit(" b/", 1)[-1]
            continue
        changed = line[:1] in ("+", "-") and not line.startswith(("+++ ", "--- "))
        backend = path.startswith("backend/") and not path.startswith(BACKEND_TESTS)
        query = changed and backend and path.endswith(".py") and QUERY.search(line[1:])
        if query and path not in found:
            found.append(path)
    return found


def gated(before: str | None, after: str | None) -> bool:
    """Whether a `package.json` change touches a key the gates read.

    `before` and `after` are the file at the merge base and at the head, `None`
    where git has no such file. A side that is missing or does not parse counts
    as a change: failing safe sends a pull request to review, never past it.
    """
    try:
        old, new = json.loads(before or ""), json.loads(after or "")
    except json.JSONDecodeError:
        return True
    if not isinstance(old, dict) or not isinstance(new, dict):
        return True
    return any(old.get(key) != new.get(key) for key in PACKAGE_GATES)


# The files whose change is a CI change only when their gate part moves, each
# with the judge that reads both sides.
GATED = {PACKAGE: gated}


def hits(
    paths: list[str],
    additions: int = 0,
    labels: list[str] | tuple[str, ...] = (),
    queries: list[str] | tuple[str, ...] = (),
    gates: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """The triggers a change hits, each with what tripped it; empty when none.

    `queries` are the files [`querying`] found; `gates` the [`GATED`] files
    whose judge said their gate part changed.
    """
    found = []
    for trigger, patterns in TRIGGERS.items():
        touched = sorted(p for p in paths if counts(patterns, p))
        if trigger == "database access":
            touched = sorted({*touched, *queries})
        if trigger == GATES:
            touched = sorted({*touched, *(g for g in gates if g in paths)})
        if touched:
            more = f" (+{len(touched) - 3} more)" if len(touched) > 3 else ""
            found.append(f"{trigger}: {', '.join(touched[:3])}{more}")
    if REFACTOR_LABEL in labels:
        found.append(f"refactor: labelled `{REFACTOR_LABEL}`")
    elif additions > REFACTOR_LINES:
        found.append(f"refactor: {additions} lines added (over {REFACTOR_LINES})")
    return found


# A review is cheaper at `medium`, and loses little there when the change is
# small and touches neither the database nor auth: the two places a missed bug
# leaks one user's data to another. Frontend app code is `medium` at any size;
# the frontend's gate code keeps the size limit, like every other gate.
MEDIUM_UNDER_LINES = 450
ALWAYS_HIGH = ("database access", "auth")
FRONTEND = "frontend/"


def level(found: list[str], paths: list[str], changed: int) -> str:
    """The effort the review runs at: `high`, or `medium` for a lighter change.

    `found` is what [`hits`] returned; `changed` the lines added and removed.
    """
    hit = {line.split(":")[0] for line in found}
    if hit & set(ALWAYS_HIGH):
        return "high"
    frontend_app = all(p.startswith(FRONTEND) for p in paths) and GATES not in hit
    return "medium" if frontend_app or changed < MEDIUM_UNDER_LINES else "high"


# A diff this file or the queue parses is git's own, whatever this machine's
# config says: no external or text-converting diff, no colour, no renames, and
# the `a/` and `b/` prefixes [`querying`] reads (`diff.noprefix` and
# `diff.mnemonicPrefix` would change them).
PLAIN_DIFF = (
    "--no-ext-diff",
    "--no-textconv",
    "--no-color",
    "--no-renames",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)
UPSTREAM = "origin/main"
BACKEND_CODE = (":(top)backend", ":(top,exclude)backend/tests")


NO_TRIGGER = "no trigger: the review is not required, unless a `refactor` label asks for it."


def report(paths: list[str], added: int, removed: int, queries: list[str], gates: list[str]) -> str:
    """The triggers hit, one per line, then the level; or that there is none."""
    found = hits(paths, added, (), queries, gates)
    if not found:
        return NO_TRIGGER
    return "\n".join([*found, f"level: {level(found, paths, added + removed)}"])


def main(head: str = "HEAD", cwd: str = ".") -> str:
    """[`report`] for `head` against its merge base with `origin/main`.

    Only what is committed counts. It gathers what the merge queue gathers
    (`tools/merge_queue/judge.py`): the paths, the lines, the queries and both
    sides of each [`GATED`] file.
    """

    def git(*args: str) -> subprocess.CompletedProcess:
        command = ["git", "-c", "core.quotePath=false", *args]
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)

    def ask(*args: str) -> str:
        done = git(*args)
        if done.returncode != 0:
            raise SystemExit(f"review-triggers: git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout

    def show(rev: str, path: str) -> str | None:
        done = git("show", f"{rev}:{path}")
        return done.stdout if done.returncode == 0 else None

    spec = f"{UPSTREAM}...{head}"
    rows = [
        line.split("\t", 2) for line in ask("diff", *PLAIN_DIFF, "--numstat", spec).splitlines()
    ]
    paths = [path for _, _, path in rows]
    added = sum(int(row[0]) for row in rows if row[0].isdigit())
    removed = sum(int(row[1]) for row in rows if row[1].isdigit())
    queries = querying(ask("diff", *PLAIN_DIFF, "-U0", spec, "--", *BACKEND_CODE))
    base = ask("merge-base", UPSTREAM, head).strip()
    gates = [p for p, moved in GATED.items() if p in paths and moved(show(base, p), show(head, p))]
    return report(paths, added, removed, queries, gates)


def planned(paths: list[str]) -> str:
    """The triggers paths not yet written would hit, by path alone."""
    return "\n".join(hits(paths)) or NO_TRIGGER


if __name__ == "__main__":
    asked = sys.argv[1:]
    print(planned(asked[1:]) if asked[:1] == ["--paths"] else main(*asked[:1]))
