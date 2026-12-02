"""`.claude/`: the session hooks do what `settings.json` wires them for, and the
agent definitions are the ones the skills dispatch.

The hooks run against a scratch repository with stand-ins for `ruff`,
`prettier`, `make` and `bun` that record how they were called, so nothing here
needs a layer installed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLAUDE = ROOT / ".claude"
FORMAT = CLAUDE / "hooks/format-edit.sh"
START = CLAUDE / "hooks/session-start.sh"
# A stand-in tool: one line per call, `<its name>|<where it ran>|<its arguments>`.
RECORD = '#!/bin/sh\necho "$(basename "$0")|$PWD|$*" >> "$CALLS"\n'


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def stand_in(path: Path, script: str = RECORD) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script)
    path.chmod(0o755)


class Scratch(unittest.TestCase):
    """A scratch repository, and the calls its stand-in tools recorded."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "--quiet", "--initial-branch=main")
        self.calls = self.repo.parent / "calls"
        self.env = {**os.environ, "CALLS": str(self.calls)}

    def called(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def write(self, rel: str, text: str = "x = 1\n") -> Path:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class FormatEdit(Scratch):
    def setUp(self) -> None:
        super().setUp()
        stand_in(self.repo / "backend/.venv/bin/ruff")
        stand_in(self.repo / "frontend/node_modules/.bin/prettier")

    def edit(self, payload: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(FORMAT)], input=payload, env=self.env, capture_output=True, text=True, check=False
        )

    def edited(self, rel: str) -> list[str]:
        path = self.write(rel)
        done = self.edit(json.dumps({"tool_input": {"file_path": str(path)}}))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        return self.called()

    def test_python_is_formatted_by_ruff_on_the_backend_config(self) -> None:
        config = self.repo / "backend/pyproject.toml"
        for rel in ("backend/api/items.py", "tools/ci_paths.py"):
            with self.subTest(rel):
                self.calls.unlink(missing_ok=True)
                (call,) = self.edited(rel)
                self.assertTrue(call.startswith("ruff|"), call)
                self.assertIn("|format ", call)
                self.assertIn(f"--config {config} {self.repo / rel}", call)

    def test_a_frontend_file_is_formatted_by_prettier_from_frontend(self) -> None:
        (call,) = self.edited("frontend/src/routes/index.tsx")
        name, where, args = call.split("|")
        self.assertEqual((name, where), ("prettier", str(self.repo / "frontend")))
        self.assertIn("--write", args)
        self.assertTrue(args.endswith(str(self.repo / "frontend/src/routes/index.tsx")))

    def test_a_file_no_gate_formats_is_left_alone(self) -> None:
        for rel in ("README.md", "backend/requirements.txt", ".github/workflows/ci.yml"):
            with self.subTest(rel):
                self.assertEqual(self.edited(rel), [])

    def test_a_worktree_without_the_tool_is_left_alone(self) -> None:
        (self.repo / "backend/.venv/bin/ruff").unlink()
        (self.repo / "frontend/node_modules/.bin/prettier").unlink()
        self.assertEqual(self.edited("backend/main.py"), [])
        self.assertEqual(self.edited("frontend/src/main.tsx"), [])

    def test_a_payload_that_names_no_file_is_not_an_error(self) -> None:
        missing = json.dumps({"tool_input": {"file_path": str(self.repo / "gone.py")}})
        for payload in ("", "not json", "{}", missing):
            with self.subTest(payload):
                done = self.edit(payload)
                self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertEqual(self.called(), [])


# `make`: records the target, and fails the ones `$MAKE_FAILS` names.
MAKE = RECORD + 'for a in "$@"; do case " $MAKE_FAILS " in *" $a "*) exit 2 ;; esac; done\n'
# `bun`: the pinned version, and a recorded install.
BUN = '#!/bin/sh\n[ "$1" = --version ] && { echo 1.2.3; exit 0; }\n' + RECORD.split("\n", 1)[1]


class SessionStart(Scratch):
    def setUp(self) -> None:
        super().setUp()
        self.write("frontend/package.json", '{\n  "packageManager": "bun@1.2.3"\n}\n')
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "first")
        self.origin = self.repo.parent / "origin.git"
        git(self.repo.parent, "clone", "--quiet", "--bare", str(self.repo), str(self.origin))
        git(self.repo, "remote", "add", "origin", str(self.origin))
        bin_ = self.repo.parent / "bin"
        stand_in(bin_ / "make", MAKE)
        stand_in(bin_ / "bun", BUN)
        stand_in(bin_ / "python3.14", "#!/bin/sh\nexit 0\n")
        self.env |= {
            "PATH": f"{bin_}:{os.environ['PATH']}",
            "CLAUDE_PROJECT_DIR": str(self.repo),
            "MAKE_FAILS": "back-pins",
            "HOME": str(self.repo.parent),
        }
        self.env.pop("CLAUDE_ENV_FILE", None)

    def start(self, **env: str) -> str:
        done = subprocess.run(
            [str(START)], env={**self.env, **env}, capture_output=True, text=True, check=False
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_on_a_developers_machine_it_does_nothing(self) -> None:
        self.assertEqual(self.start(), "")
        self.assertEqual(self.start(CLAUDE_CODE_REMOTE="false"), "")
        self.assertEqual(self.called(), [])

    def test_a_cloud_container_is_readied(self) -> None:
        out = self.start(CLAUDE_CODE_REMOTE="true")
        for name in ("main", "backend", "bun", "frontend", "setup", "postgres"):
            self.assertRegex(out, rf"session-start: {name} +ok ")
        self.assertNotIn("FAIL", out)
        ran = [c.split("|")[0] + " " + c.split("|")[2] for c in self.called()]
        self.assertIn("make -s back-install", ran)
        self.assertIn("make -s setup", ran)
        self.assertIn("bun install --frozen-lockfile", ran)

    def test_a_venv_on_its_pins_is_not_reinstalled(self) -> None:
        stand_in(self.repo / "backend/.venv/bin/python", "#!/bin/sh\nexit 0\n")
        out = self.start(CLAUDE_CODE_REMOTE="true", MAKE_FAILS="")
        self.assertIn("backend/.venv on its pins", out)
        self.assertFalse([c for c in self.called() if "back-install" in c])

    def test_a_clean_stale_checkout_is_brought_to_main(self) -> None:
        other = self.repo.parent / "other"
        git(self.repo.parent, "clone", "--quiet", str(self.origin), str(other))
        (other / "new").write_text("")
        git(other, "add", "new")
        git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "second")
        git(other, "push", "--quiet", "origin", "main")
        out = self.start(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), git(other, "rev-parse", "HEAD"))
        self.assertIn("HEAD 0 behind", out)

    def test_a_failed_step_says_what_to_do_and_the_rest_still_run(self) -> None:
        out = self.start(CLAUDE_CODE_REMOTE="true", MAKE_FAILS="back-pins back-install")
        self.assertRegex(out, r"session-start: backend +FAIL ")
        self.assertIn("run: make back-install", out)
        self.assertRegex(out, r"session-start: setup +ok ")
        self.assertIn("a step failed", out)


class Wiring(unittest.TestCase):
    def test_every_hook_settings_names_exists_and_runs(self) -> None:
        settings = json.loads((CLAUDE / "settings.json").read_text())
        commands = [
            hook["command"]
            for entries in settings["hooks"].values()
            for entry in entries
            for hook in entry["hooks"]
        ]
        self.assertEqual(len(commands), 2)
        for command in commands:
            path = Path(command.replace("$CLAUDE_PROJECT_DIR", str(ROOT)))
            self.assertTrue(path.is_file() and os.access(path, os.X_OK), command)

    def test_a_force_push_is_never_allowed_onto_main(self) -> None:
        permissions = json.loads((CLAUDE / "settings.json").read_text())["permissions"]
        self.assertTrue(any("--force-with-lease" in rule for rule in permissions["allow"]))
        self.assertTrue(all(rule.rstrip(")").endswith("main") for rule in permissions["deny"]))

    def test_each_agent_is_named_for_its_file(self) -> None:
        for path in sorted((CLAUDE / "agents").glob("*.md")):
            front = path.read_text().split("---\n")[1]
            fields = dict(line.split(": ", 1) for line in front.splitlines())
            self.assertEqual(fields["name"], path.stem)
            self.assertTrue(fields["description"].strip())

    def test_the_reviewer_cannot_edit_and_works_in_its_own_worktree(self) -> None:
        front = (CLAUDE / "agents/reviewer.md").read_text().split("---\n")[1]
        self.assertRegex(front, r"(?m)^disallowedTools: .*\bEdit\b")
        self.assertRegex(front, r"(?m)^isolation: worktree$")

    def test_every_agent_a_skill_dispatches_is_defined(self) -> None:
        defined = {path.stem for path in (CLAUDE / "agents").glob("*.md")}
        for skill in sorted((CLAUDE / "skills").glob("*/SKILL.md")):
            named = set(re.findall(r'subagent_type: "([\w-]+)"', skill.read_text()))
            self.assertLessEqual(named - {"fork"}, defined, skill)
        self.assertEqual(defined, {"coder", "reviewer", "merge-fixer"})


if __name__ == "__main__":
    unittest.main()
