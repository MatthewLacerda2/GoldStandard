"""``make back-mutate-diff`` (``tools/mutate_diff.py``) mutates only the
functions the branch changed in the files mutmut mutates, reads them as the
working tree has them, refuses results for another source, and prints what
the run found without failing on a survivor.

The planning, the verdicts and the summary are tested on their own; the tests
at the end drive ``main`` against a real repository, mutmut faked."""

import json

import pytest
from mutmut.mutation.file_mutation import mutate_file_contents

from tests.tools.scratch_repo import CHECKOUT, GUARD, GUARD_SOURCE
from tools import mutate, mutate_diff
from tools import mutation_source as source

ALLOWED = "utils.guard.x_allowed__mutmut_*"
SURVIVOR = "utils.guard.x_allowed__mutmut_2"


def _plan(text: str, lines: set[int]) -> mutate_diff.Plan:
    plan = mutate_diff.Plan()
    mutate_diff.plan_file(plan, GUARD, text, lines)
    return plan


def test_only_the_changed_function_is_planned():
    plan = _plan(GUARD_SOURCE, {9})
    assert list(plan.functions) == [ALLOWED] and plan.unmutated == []


def test_a_change_in_a_nested_function_plans_the_method_holding_it():
    assert list(_plan(GUARD_SOURCE, {17}).functions) == ["utils.guard.xǁCheckerǁcheck__mutmut_*"]


def test_a_changed_function_mutmut_skips_is_named_as_unmutated():
    plan = _plan(GUARD_SOURCE, {24})  # inside the decorated function
    assert plan.functions == {} and plan.unmutated == ["utils.guard.x_decorated"]


STRAY = """\
class Outer:
    class Inner:
        def deep(self):
            return 1 + 1


if True:

    def gated():
        return 2 + 2
"""


def test_a_changed_function_mutmut_skips_for_where_it_sits_is_named_as_unmutated():
    plan = _plan(STRAY, {4, 10})
    assert plan.functions == {}
    assert plan.unmutated == ["utils.guard.Outer.Inner.deep", "utils.guard.gated"]
    assert _plan(STRAY, {1}).unmutated == []  # a changed class line is no function


def test_a_file_in_scope_that_does_not_parse_is_named():
    with pytest.raises(mutate_diff.Unreadable, match=f"{GUARD}, line 2"):
        _plan("def f(n):\n    return n * (2\n", {2})


def test_a_line_removed_from_inside_a_function_is_a_change_to_it():
    diff = f"diff --git a/{GUARD} b/{GUARD}\n--- a/{GUARD}\n+++ b/{GUARD}\n@@ -10 +9,0 @@\n-x\n"
    assert source.diff_lines(diff) == {GUARD: {9, 10}}


def test_a_deleted_file_is_keyed_by_the_path_it_had():
    diff = f"diff --git a/{GUARD} b/{GUARD}\n--- a/{GUARD}\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-x\n"
    assert list(source.diff_lines(diff)) == [GUARD]


def _results(root, text: str = GUARD_SOURCE, overrides: dict[str, int] | None = None) -> None:
    """mutmut's results for the guard as a run over ``text`` leaves them:
    every mutant killed (exit code 1) unless ``overrides`` says otherwise."""
    mutated = mutate_file_contents(GUARD, text)
    codes = {f"utils.guard.{m}": 1 for m in mutated.mutant_names} | (overrides or {})
    meta = root / "backend" / "mutants" / "utils" / "guard.py.meta"
    meta.parent.mkdir(parents=True, exist_ok=True)
    payload = {"exit_code_by_key": codes, "hash_by_function_name": mutated.hash_by_function_name}
    meta.write_text(json.dumps(payload))


def test_verdicts_are_read_from_mutmuts_results(tmp_path):
    _results(tmp_path, overrides={SURVIVOR: 0})
    found, stale = mutate_diff.verdicts(tmp_path, _plan(GUARD_SOURCE, {9}))
    assert stale == [] and found[SURVIVOR] == "survived"
    assert set(found.values()) == {"killed", "survived"}


def test_results_cut_off_mid_write_are_stale_not_a_crash(tmp_path):
    _results(tmp_path)
    meta = tmp_path / "backend" / "mutants" / "utils" / "guard.py.meta"
    meta.write_text(meta.read_text()[:40])
    assert mutate_diff.verdicts(tmp_path, _plan(GUARD_SOURCE, {9}))[1] == ["utils.guard.x_allowed"]


def test_results_for_another_source_or_short_of_a_verdict_are_stale(tmp_path):
    edited = GUARD_SOURCE.replace("attempts < LIMIT", "attempts <= LIMIT")
    _results(tmp_path)  # a run over the old source
    assert mutate_diff.verdicts(tmp_path, _plan(edited, {11}))[1] == ["utils.guard.x_allowed"]
    _results(tmp_path, overrides={"utils.guard.x_allowed__mutmut_1": None})  # not checked yet
    assert mutate_diff.verdicts(tmp_path, _plan(GUARD_SOURCE, {9}))[1] == ["utils.guard.x_allowed"]


def test_the_summary_names_each_mutant_not_killed_and_each_function_not_mutated(tmp_path):
    plan = _plan(GUARD_SOURCE, {9, 24})
    _results(tmp_path, overrides={SURVIVOR: 0})
    found, _ = mutate_diff.verdicts(tmp_path, plan)
    text = mutate_diff.summary(plan, found)
    assert f"{len(found)} mutant(s) of 1 changed function(s)" in text
    assert f"{len(found) - 1} killed · 1 survived" in text
    assert f"  survived: {SURVIVOR}" in text
    assert "utils.guard.x_allowed__mutmut_1" not in text  # killed: counted, not listed
    assert text.endswith("says nothing about:\n  utils.guard.x_decorated")


def test_the_scope_is_mutmuts_own_and_every_path_of_it_exists():
    paths = mutate_diff.scope(CHECKOUT)
    assert "backend/utils" in paths
    assert [p for p in paths if not (CHECKOUT / p).exists()] == []


def test_native_windows_is_refused_before_any_work(monkeypatch, capsys):
    monkeypatch.setattr(mutate.platform, "system", lambda: "Windows")
    monkeypatch.setattr(mutate_diff.subprocess, "run", pytest.fail)  # no git
    assert mutate_diff.main([]) == 2
    assert "WSL" in capsys.readouterr().err


# Against a real repository; mutmut's run is faked.


def _base(repo) -> str:
    return repo.git("merge-base", "origin/main", "HEAD").strip()


def test_a_path_with_a_space_or_an_accent_is_read_as_it_is(repo):
    path = "backend/utils/my dir/ação.py"
    repo.write(path, "def f(x):\n    return x\n")
    repo.commit()
    repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    repo.edit(path, "return x", "return x + 1")
    assert mutate_diff.changed_lines(repo.root, _base(repo), ["backend/utils"]) == {path: {2}}
    assert list(mutate_diff.plan(repo.root, _base(repo)).functions) == [
        "utils.my dir.ação.x_f__mutmut_*"
    ]


def test_a_users_git_config_does_not_change_what_is_read(repo):
    for key, value in (("diff.noprefix", "true"), ("color.diff", "always")):
        repo.git("config", key, value)
    repo.git("config", "diff.interHunkContext", "20")  # would join both hunks into one
    repo.edit(GUARD, "LIMIT = 3", "LIMIT = 4")
    repo.edit(GUARD, "1 + 1", "1 + 2")
    assert mutate_diff.changed_lines(repo.root, _base(repo), [GUARD]) == {GUARD: {5, 24}}


def test_only_what_the_working_tree_still_holds_in_mutmuts_scope_is_read(repo):
    repo.edit("backend/services/fuel.py", "n * 2", "n * 3")  # outside the scope
    repo.write("backend/utils/notes.txt", "not Python\n")
    (repo.root / GUARD).unlink()
    assert mutate_diff.changed_lines(repo.root, _base(repo), mutate_diff.scope(repo.root)) == {}


@pytest.fixture
def runs(monkeypatch, repo) -> list[list[str]]:
    """``make back-mutate`` as if it ran: what it was handed, and the results
    it would leave for the source the repository has now."""
    calls: list[list[str]] = []

    def run(names: list[str]) -> int:
        calls.append(names)
        _results(repo.root, (repo.root / GUARD).read_text(), {SURVIVOR: 0})
        return 0

    monkeypatch.setattr(mutate, "main", run)
    return calls


def test_main_mutates_the_changed_function_and_a_survivor_is_printed_not_failed(repo, runs, capsys):
    repo.edit(GUARD, '"admin"', '"owner"')  # allowed, nothing else
    repo.commit()
    assert mutate_diff.main([], root=repo.root) == 0
    assert runs == [[ALLOWED]]
    assert f"  survived: {SURVIVOR}" in capsys.readouterr().out


def test_main_counts_what_is_not_committed_and_a_file_git_does_not_track(repo, runs):
    repo.edit(GUARD, "value.strip()", "value.lstrip()")
    repo.write("backend/utils/fresh.py", "def double(n):\n    return n * 2\n")
    assert mutate_diff.main(["--no-run"], root=repo.root) == 2  # no results for them yet
    assert runs == []
    plan = mutate_diff.plan(repo.root, _base(repo))
    assert list(plan.functions) == [
        "utils.fresh.x_double__mutmut_*",
        "utils.guard.xǁCheckerǁcheck__mutmut_*",
    ]


def test_main_says_which_base_it_compared_with(repo, runs, capsys):
    mutate_diff.main([], root=repo.root)
    assert f"against {_base(repo)[:9]}, the merge base with origin/main" in capsys.readouterr().out


def test_main_refuses_without_a_merge_base_or_a_file_that_parses(repo, runs, capsys):
    repo.edit(GUARD, "1 + 1", "1 + (1")
    assert mutate_diff.main([], root=repo.root) == 2
    assert f"cannot plan, {GUARD}, line" in capsys.readouterr().err
    repo.git("update-ref", "-d", "refs/remotes/origin/main")
    assert mutate_diff.main([], root=repo.root) == 2
    assert runs == [] and "git fetch origin" in capsys.readouterr().err


def test_main_runs_nothing_when_no_function_in_scope_changed(repo, runs, capsys):
    repo.edit("backend/services/fuel.py", "n * 2", "n * 3")
    repo.edit(GUARD, "LIMIT = 3", "LIMIT = 4")  # outside every function
    assert mutate_diff.main([], root=repo.root) == 0
    assert runs == [] and "changed no function" in capsys.readouterr().out


def test_no_run_refuses_results_that_are_for_another_source(repo, runs, capsys):
    _results(repo.root)
    repo.edit(GUARD, '"admin"', '"owner"')
    assert mutate_diff.main(["--no-run"], root=repo.root) == 2
    assert runs == [] and "not for this source" in capsys.readouterr().err
    _results(repo.root, (repo.root / GUARD).read_text())
    assert mutate_diff.main(["--no-run"], root=repo.root) == 0
