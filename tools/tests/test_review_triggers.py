"""`tools/review_triggers.py`: which changes owe an independent review, and that
the skill's *When* names no path the list misses."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from tools import review_triggers
from tools.ci_paths import counts

SKILL = Path(__file__).resolve().parents[2] / ".claude/skills/independent-review/SKILL.md"


def hit(*paths: str, **more) -> list[str]:
    return [line.split(":")[0] for line in review_triggers.hits(list(paths), **more)]


def skill_paths() -> list[str]:
    """Every path the skill's *When* section names in backticks."""
    text = SKILL.read_text()
    when = text.split("\n## When\n", 1)[1].split("\n## ", 1)[0]
    tokens = re.findall(r"`([^`\s]+)`", when)
    return [t for t in tokens if "/" in t or re.search(r"\.\w+$", t) or t == "Makefile"]


class Triggers(unittest.TestCase):
    def test_each_trigger_by_its_paths(self) -> None:
        self.assertEqual(hit("backend/repositories/items.py"), ["database access"])
        self.assertEqual(hit("frontend/src/lib/schemas/items.ts"), ["the API contract"])
        self.assertEqual(hit("backend/api/endpoints.py"), ["auth"])
        self.assertEqual(hit(".github/workflows/ci.yml", "tools/x.py"), ["CI and the gates"])
        self.assertEqual(hit("frontend/tsconfig.app.json"), ["CI and the gates"])
        self.assertEqual(hit("frontend/scripts/contract/baseline.txt"), ["CI and the gates"])

    def test_each_piece_of_the_auth_code_is_auth(self) -> None:
        for path in (
            "backend/utils/security.py",
            "backend/api/deps.py",
            "backend/api/v1/auth.py",
            "backend/core/rate_limiter.py",
            "frontend/src/lib/api/client.ts",
        ):
            self.assertEqual(hit(path), ["auth"], path)

    def test_everything_else_owes_nothing(self) -> None:
        self.assertEqual(
            hit("README.md", "frontend/src/routes/login.tsx", "backend/api/v1/x.py"), []
        )

    def test_a_query_outside_the_repositories_is_database_access(self) -> None:
        diff = (
            "diff --git a/backend/api/v1/x.py b/backend/api/v1/x.py\n"
            "+    rows = await session.execute(select(Item))\n"
            "diff --git a/backend/tests/t.py b/backend/tests/t.py\n"
            "+    await session.execute(select(Item))\n"
        )
        found = review_triggers.querying(diff)
        self.assertEqual(found, ["backend/api/v1/x.py"])
        self.assertEqual(hit("backend/api/v1/x.py", queries=found), ["database access"])

    def test_package_json_counts_only_when_a_gate_key_changes(self) -> None:
        old = json.dumps({"scripts": {"check": "tsc"}, "dependencies": {"a": "1"}})
        bump = json.dumps({"scripts": {"check": "tsc"}, "dependencies": {"a": "2"}})
        gate = json.dumps({"scripts": {"check": "true"}, "dependencies": {"a": "1"}})
        self.assertFalse(review_triggers.gated(old, bump))
        self.assertTrue(review_triggers.gated(old, gate))
        self.assertTrue(review_triggers.gated(None, old))
        package = review_triggers.PACKAGE
        self.assertEqual(hit(package, gates=[package]), ["CI and the gates"])
        self.assertEqual(hit(package), [])

    def test_a_refactor_is_its_label_or_its_size(self) -> None:
        self.assertEqual(hit("x.py", labels=["refactor"]), ["refactor"])
        self.assertEqual(hit("x.py", additions=review_triggers.REFACTOR_LINES + 1), ["refactor"])
        self.assertEqual(hit("x.py", additions=review_triggers.REFACTOR_LINES), [])


class TheSkill(unittest.TestCase):
    def test_every_path_its_when_names_is_a_trigger_here(self) -> None:
        paths = skill_paths()
        self.assertIn("backend/repositories/", paths)  # the section is still read
        patterns = [p for group in review_triggers.TRIGGERS.values() for p in group]
        for path in paths:
            probe = f"{path}probe.py" if path.endswith("/") else path
            self.assertTrue(counts(tuple(patterns), probe), f"{path} is in the skill, not here")

    def test_the_skill_points_here(self) -> None:
        self.assertIn("tools/review_triggers.py", SKILL.read_text())

    def test_no_agent_doc_pipes_into_it(self) -> None:
        # It reads git or `--paths`, never stdin: a piped command is answered
        # about something else.
        claude = SKILL.parents[2]
        for doc in sorted([*claude.glob("skills/*/*.md"), *claude.glob("agents/*.md")]):
            flat = " ".join(doc.read_text(encoding="utf-8").split())
            self.assertNotIn("| python3.14 -m tools.review_triggers", flat, doc)


class Level(unittest.TestCase):
    def level(self, changed: int, *paths: str) -> str:
        found = review_triggers.hits(list(paths))
        return review_triggers.level(found, list(paths), changed)

    def test_a_small_change_is_medium_and_a_large_one_high(self) -> None:
        self.assertEqual(self.level(449, "Makefile"), "medium")
        self.assertEqual(self.level(450, "Makefile"), "high")

    def test_the_database_and_auth_are_high_however_small(self) -> None:
        self.assertEqual(self.level(5, "backend/repositories/item.py"), "high")
        self.assertEqual(self.level(5, "backend/utils/security.py"), "high")

    def test_frontend_app_code_is_medium_however_large(self) -> None:
        self.assertEqual(self.level(2000, "frontend/src/lib/schemas/item.ts"), "medium")
        self.assertEqual(self.level(2000, "frontend/src/lib/schemas/item.ts", "Makefile"), "high")

    def test_frontend_gate_code_keeps_the_size_limit(self) -> None:
        self.assertEqual(self.level(449, "frontend/scripts/contract/check.ts"), "medium")
        self.assertEqual(self.level(450, "frontend/scripts/contract/check.ts"), "high")
        self.assertEqual(self.level(450, "frontend/eslint-rules/no-raw.ts"), "high")

    def test_auth_in_the_frontend_is_still_high(self) -> None:
        self.assertEqual(self.level(5, "frontend/src/lib/api/client.ts"), "high")


class Report(unittest.TestCase):
    def test_it_prints_the_triggers_and_level_or_says_none(self) -> None:
        self.assertEqual(
            review_triggers.report(["Makefile"], 1, 0, [], []),
            "CI and the gates: Makefile\nlevel: medium",
        )
        self.assertIn("no trigger", review_triggers.report(["README.md"], 1, 0, [], []))
        self.assertIn("no trigger", review_triggers.report([], 0, 0, [], []))

    def test_the_lines_added_and_removed_both_count(self) -> None:
        self.assertTrue(review_triggers.report(["Makefile"], 300, 150, [], []).endswith("high"))

    def test_planned_paths_are_judged_by_path_alone(self) -> None:
        self.assertEqual(
            review_triggers.planned(["backend/repositories/item.py"]),
            "database access: backend/repositories/item.py",
        )
        self.assertIn("no trigger", review_triggers.planned(["README.md"]))

    def test_a_large_change_is_a_refactor(self) -> None:
        self.assertIn("refactor: 1001", review_triggers.report(["README.md"], 1001, 0, [], []))


def git(cwd: Path, *args: str) -> None:
    who = ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")
    subprocess.run(["git", *who, *args], cwd=cwd, capture_output=True, check=True)


class CommandLine(unittest.TestCase):
    """`main` on a scratch repository: it gathers what the merge queue gathers."""

    def setUp(self) -> None:
        hermetic = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        self.enterContext(mock.patch.dict(os.environ, hermetic))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        git(self.root, "init", "-q", "-b", "main")
        self.write("frontend/package.json", '{"scripts": {"lint": "eslint"}, "version": "1"}')
        self.write("frontend/src/lib/schemas/item.ts", "export {};\n")
        self.commit("base")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def commit(self, message: str) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def main(self) -> str:
        return review_triggers.main(cwd=str(self.root))

    def test_a_query_outside_the_repositories_makes_it_high(self) -> None:
        self.write("backend/services/item.py", "rows = session.execute(q)\n")
        self.write("backend/tests/test_item.py", "session.execute(q)\n")
        self.commit("query")
        self.assertEqual(self.main(), "database access: backend/services/item.py\nlevel: high")

    def test_a_gate_key_of_package_json_is_frontend_gate_code(self) -> None:
        self.write("frontend/src/lib/schemas/item.ts", "export {};\n" * 500)
        self.write("frontend/package.json", '{"scripts": {"lint": "true"}, "version": "1"}')
        self.commit("lint off")
        self.assertIn("CI and the gates: frontend/package.json", self.main())
        self.assertTrue(self.main().endswith("level: high"))

    def test_another_key_of_package_json_is_not(self) -> None:
        self.write("frontend/package.json", '{"scripts": {"lint": "eslint"}, "version": "2"}')
        self.commit("bump")
        self.assertIn("no trigger", self.main())

    def test_it_says_when_git_cannot_answer(self) -> None:
        with self.assertRaises(SystemExit) as failed:
            review_triggers.main("no-such-commit", cwd=str(self.root))
        self.assertIn("review-triggers: git", str(failed.exception))


class AuthIsMutated(unittest.TestCase):
    def test_every_auth_file_that_holds_a_function_is_in_mutmuts_scope(self) -> None:
        # backend/CLAUDE.md asks for a mutation run on a branch that changes auth
        # code; `make back-mutate-diff` reads only `[tool.mutmut] source_paths`,
        # so auth code outside them would get "changed no function".
        root = SKILL.parents[3]
        config = tomllib.loads((root / "backend/pyproject.toml").read_text(encoding="utf-8"))
        scope = [f"backend/{path}" for path in config["tool"]["mutmut"]["source_paths"]]
        for path in review_triggers.TRIGGERS["auth"]:
            if not path.endswith(".py"):
                continue
            tree = ast.parse((root / path).read_text(encoding="utf-8"))
            if not any(
                isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) for n in ast.walk(tree)
            ):
                continue
            with self.subTest(path):
                self.assertTrue(
                    any(path == s or path.startswith(f"{s}/") for s in scope),
                    f"{path} is auth code mutmut never mutates: add it to source_paths",
                )


if __name__ == "__main__":
    unittest.main()
