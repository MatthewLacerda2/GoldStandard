"""`make back-mutate-diff`: mutation on the functions this branch changed.

Finds the files mutmut mutates (``[tool.mutmut] source_paths`` in
``pyproject.toml``) that differ from the merge base with ``origin/main``, the
functions in them whose lines changed, and runs mutmut on every mutant of
those functions and nothing else, through ``make back-mutate``'s driver
(``tools/mutate.py``). Then it prints what the run found, for whoever ran it
to judge: the count of each verdict, every mutant not killed, and every changed
function mutmut makes no mutant of.

- It reads the working tree, the files mutmut itself mutates: a change not
  committed yet counts, and so does a file git does not track yet.
- A changed function with no mutant is one the run says nothing about: mutmut
  skips a decorated function, so every route handler. So is what changed
  outside every function (a constant, an import), which is not listed.
- ``--no-run`` prints the same from the results already in ``mutants/``, as
  they stand after rerunning one mutant alone (``make back-mutate ONLY=...``).
  It refuses results that are not for the current source of every function.

Exit status: mutmut's when it fails, 2 on a refusal, 0 otherwise. A mutant that
survived is something to read, never a failure. Usage, from ``backend/``
(needs Postgres up)::

    python -m tools.mutate_diff             # run, and print what was found
    python -m tools.mutate_diff --no-run    # print it from the existing results

What to do with a survivor: backend/CLAUDE.md, "Mutation testing".
"""

import json
import subprocess
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from mutmut.mutation.file_mutation import mutate_file_contents
from mutmut.stats import status_by_exit_code
from mutmut.utils.format_utils import mangled_name_from_mutant_name

from tools import mutate
from tools import mutation_source as source

BASE_REF = "origin/main"
# Paths as they are: unquoted, a non-ASCII name included.
GIT = ("git", "-c", "core.quotePath=false")
# Pinned against a user's git config: the prefixes `mutation_source` reads,
# and hunks that hold changed lines only.
DIFF = (
    "diff",
    "--no-color",
    "--no-ext-diff",
    "--no-renames",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    "--inter-hunk-context=0",
    "-U0",
)
# A mutant in any other state is listed for the reader.
SETTLED = frozenset({"killed", "caught by type check"})
_ALL_MUTANTS = "__mutmut_*"


@dataclass
class Planned:
    """One changed function mutmut mutates."""

    path: str
    function: str  # as mutmut's results key it: `x_name`
    mutants: int
    mutmut_hash: str  # of its source, for telling stale results apart


@dataclass
class Plan:
    functions: dict[str, Planned] = field(default_factory=dict)  # glob -> function
    unmutated: list[str] = field(default_factory=list)  # changed, with no mutant


def plan_file(plan: Plan, path: str, text: str, lines: set[int]) -> None:
    """Add one file's changed functions to ``plan``.

    The mutants are mutmut's own (``mutate_file_contents``, what ``mutmut run``
    writes into ``mutants/``), so whatever mutmut skips agrees with the run."""
    mutated = mutate_file_contents(path, text)
    per_function = Counter(mangled_name_from_mutant_name(m) for m in mutated.mutant_names)
    module = source.module_name(path)
    for function in source.changed_functions(text, lines):
        if n := per_function.get(function):
            theirs = mutated.hash_by_function_name.get(function, "")
            glob = f"{module}.{function}{_ALL_MUTANTS}"
            plan.functions[glob] = Planned(path, function, n, theirs)
        else:
            plan.unmutated.append(f"{module}.{function}")


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        [*GIT, *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def scope(root: Path) -> list[str]:
    """The paths mutmut mutates, from the repository's root."""
    config = tomllib.loads((root / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    return [f"backend/{path}" for path in config["tool"]["mutmut"]["source_paths"]]


def changed_lines(root: Path, base: str, paths: list[str]) -> dict[str, set[int]]:
    """Each Python file under ``paths`` the working tree holds that differs
    from ``base``, with its changed lines: every line of a file git does not
    track yet."""
    found = source.diff_lines(_git(root, *DIFF, base, "--", *paths))
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths)
    for path in untracked.split("\0"):
        if path.endswith(".py"):
            lines = (root / path).read_text(encoding="utf-8").count("\n") + 1
            found[path] = set(range(1, lines + 1))
    return {p: n for p, n in found.items() if p.endswith(".py") and (root / p).is_file()}


def plan(root: Path, base: str) -> Plan:
    """What to run: the functions the working tree changed since ``base`` in
    the files mutmut mutates."""
    result = Plan()
    for path, lines in sorted(changed_lines(root, base, scope(root)).items()):
        plan_file(result, path, (root / path).read_text(encoding="utf-8"), lines)
    return result


def _meta(root: Path, path: str) -> dict:
    meta = root / "backend" / "mutants" / f"{path.removeprefix('backend/')}.meta"
    return json.loads(meta.read_text()) if meta.is_file() else {}


def verdicts(root: Path, work: Plan) -> tuple[dict[str, str], list[str]]:
    """Every planned mutant's verdict, and the functions whose results are
    stale: for another source than this one, or short of a verdict."""
    found: dict[str, str] = {}
    stale: list[str] = []
    for glob, planned in work.functions.items():
        meta = _meta(root, planned.path)
        prefix = glob.removesuffix("*")
        codes = {k: v for k, v in meta.get("exit_code_by_key", {}).items() if k.startswith(prefix)}
        found.update({k: status_by_exit_code[v] for k, v in codes.items()})
        fresh = meta.get("hash_by_function_name", {}).get(planned.function) == planned.mutmut_hash
        complete = len(codes) == planned.mutants and None not in codes.values()
        if not (fresh and complete):
            stale.append(glob.removesuffix(_ALL_MUTANTS))
    return found, stale


def summary(work: Plan, found: dict[str, str]) -> str:
    """What the run found, as the lines printed: the count of each verdict,
    then every mutant not killed and every changed function with no mutant."""
    lines = []
    if work.functions:
        counts = Counter(found.values())
        tally = " · ".join(f"{n} {status}" for status, n in sorted(counts.items()))
        lines.append(
            f"[back-mutate-diff] {len(found)} mutant(s) of {len(work.functions)} changed"
            f" function(s): {tally}"
        )
        lines += [f"  {s}: {name}" for name, s in sorted(found.items()) if s not in SETTLED]
    if work.unmutated:
        lines.append(
            "[back-mutate-diff] changed, with no mutant (decorated, or nothing in it to"
            " mutate), so the run says nothing about:"
        )
        lines += [f"  {name}" for name in work.unmutated]
    return "\n".join(lines)


def main(argv: list[str], root: Path = mutate.REPO_ROOT) -> int:
    if mutate.native_windows():
        return 2
    work = plan(root, _git(root, "merge-base", BASE_REF, "HEAD").strip())
    if not work.functions and not work.unmutated:
        print("[back-mutate-diff] the branch changed no function in the files mutmut mutates")
        return 0
    if work.functions:
        print(f"[back-mutate-diff] changed functions with mutants: {', '.join(work.functions)}")
        if "--no-run" not in argv and (code := mutate.main(list(work.functions))):
            return code
    found, stale = verdicts(root, work)
    if stale:
        print(
            f"[back-mutate-diff] the results in mutants/ are not for this source: {', '.join(stale)};"
            " run without NO_RUN",
            file=sys.stderr,
        )
        return 2
    print(summary(work, found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
