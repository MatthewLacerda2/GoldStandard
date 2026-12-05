"""`.claude/`: the session hooks do what `settings.json` wires them for, and the
agent definitions are the ones the skills dispatch.

The hooks run against a scratch repository with stand-ins for `ruff`,
`prettier`, `make`, `bun` and `curl` that record how they were called, so
nothing here needs a layer installed, and nothing is installed on the machine
that runs it.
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
# Git as a fresh machine has it: no signing, no hooks path, no identity of the
# developer's, and nothing a hook under test could read from their config.
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV}
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True
    )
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
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "--quiet", "--initial-branch=main")
        self.calls = self.tmp / "calls"
        self.env = {**os.environ, **GIT_ENV, "CALLS": str(self.calls)}
        # Whatever session runs the tests, the hooks see none of it.
        for name in ("CLAUDE_CODE_REMOTE", "CLAUDE_ENV_FILE", "CLAUDE_PROJECT_DIR"):
            self.env.pop(name, None)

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

    def edited(self, rel: str, through: Path | None = None) -> list[str]:
        path = self.write(rel)
        named = (through or self.repo) / rel
        done = self.edit(json.dumps({"tool_input": {"file_path": str(named)}}))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertTrue(path.is_file())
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

    def test_a_file_reached_through_a_symlink_is_formatted_too(self) -> None:
        link = self.tmp / "link"
        link.symlink_to(self.repo)
        (call,) = self.edited("tools/ci_paths.py", through=link)
        self.assertTrue(call.endswith(str(self.repo / "tools/ci_paths.py")), call)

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
# `bun`: the version `$BUN_SAYS` names, and a recorded install.
BUN = (
    '#!/bin/sh\n[ "$1" = --version ] && { echo "$BUN_SAYS"; exit 0; }\n' + RECORD.split("\n", 1)[1]
)
# `curl`: recorded, and unreachable.
CURL = RECORD + "exit 6\n"


class SessionStart(Scratch):
    def setUp(self) -> None:
        super().setUp()
        self.write("frontend/package.json", '{\n  "packageManager": "bun@1.2.3"\n}\n')
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "first")
        self.origin = self.tmp / "origin.git"
        git(self.tmp, "clone", "--quiet", "--bare", str(self.repo), str(self.origin))
        git(self.repo, "remote", "add", "origin", str(self.origin))
        self.bin = self.tmp / "bin"
        stand_in(self.bin / "make", MAKE)
        stand_in(self.bin / "bun", BUN)
        stand_in(self.bin / "curl", CURL)
        stand_in(self.bin / "python3.14", "#!/bin/sh\nexit 0\n")
        self.env |= {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "CLAUDE_PROJECT_DIR": str(self.repo),
            "MAKE_FAILS": "back-pins",
            "BUN_SAYS": "1.2.3",
            "HOME": str(self.tmp),
            "BUN_INSTALL": str(self.tmp / "bun"),
        }

    def start(self, **env: str) -> str:
        done = subprocess.run(
            [str(START)], env={**self.env, **env}, capture_output=True, text=True, check=False
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def ran(self) -> list[str]:
        return [call.split("|")[0] + " " + call.split("|")[2] for call in self.called()]

    def push_to_main(self) -> str:
        """A commit on `origin`'s main this checkout has not seen; its hash."""
        other = self.tmp / "other"
        git(self.tmp, "clone", "--quiet", str(self.origin), str(other))
        (other / "new").write_text("")
        git(other, "add", "new")
        git(other, "commit", "-qm", "second")
        git(other, "push", "--quiet", "origin", "main")
        return git(other, "rev-parse", "HEAD")

    def test_on_a_developers_machine_it_does_nothing(self) -> None:
        self.assertEqual(self.start(), "")
        self.assertEqual(self.start(CLAUDE_CODE_REMOTE="false"), "")
        self.assertEqual(self.called(), [])

    def test_a_cloud_container_is_readied(self) -> None:
        out = self.start(CLAUDE_CODE_REMOTE="true")
        for name in ("main", "backend", "bun", "frontend", "setup", "postgres"):
            self.assertRegex(out, rf"session-start: {name} +ok ")
        self.assertNotIn("FAIL", out)
        ran = self.ran()
        self.assertIn("make -s back-install", ran)
        self.assertIn("make -s setup", ran)
        self.assertIn("bun install --frozen-lockfile", ran)
        self.assertFalse([call for call in ran if call.startswith("curl")])

    def test_a_venv_on_its_pins_is_not_reinstalled(self) -> None:
        stand_in(self.repo / "backend/.venv/bin/python", "#!/bin/sh\nexit 0\n")
        out = self.start(CLAUDE_CODE_REMOTE="true", MAKE_FAILS="")
        self.assertIn("backend/.venv on its pins", out)
        self.assertFalse([call for call in self.ran() if "back-install" in call])

    def test_a_clean_stale_checkout_is_brought_to_main(self) -> None:
        tip = self.push_to_main()
        out = self.start(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), tip)
        self.assertIn("HEAD 0 behind", out)

    def test_a_checkout_holding_work_is_left_where_it_is(self) -> None:
        before = git(self.repo, "rev-parse", "HEAD")
        self.push_to_main()
        self.write("untracked.txt")
        out = self.start(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)
        self.assertIn("HEAD 1 behind", out)

    def test_a_clone_of_one_other_branch_still_gets_main(self) -> None:
        git(self.repo, "push", "--quiet", "origin", "main:side")
        single = self.tmp / "single"
        only = ("--single-branch", "--branch", "side")
        git(self.tmp, "clone", "--quiet", *only, str(self.origin), str(single))
        tip = self.push_to_main()
        self.start(CLAUDE_CODE_REMOTE="true", CLAUDE_PROJECT_DIR=str(single))
        self.assertEqual(git(single, "rev-parse", "origin/main"), tip)

    def test_bun_already_installed_off_the_path_is_not_downloaded_again(self) -> None:
        (self.bin / "bun").rename(self.tmp / "bun-moved")
        stand_in(self.tmp / "bun/bin/bun", BUN)
        out = self.start(CLAUDE_CODE_REMOTE="true")
        self.assertRegex(out, r"session-start: bun +ok .* bun 1\.2\.3")
        self.assertRegex(out, r"session-start: frontend +ok ")
        self.assertFalse([call for call in self.ran() if call.startswith("curl")])
        self.assertIn(f"export PATH={self.tmp}/bun/bin:$PATH", out)

    def test_a_bun_that_could_not_be_installed_is_a_failed_step(self) -> None:
        out = self.start(CLAUDE_CODE_REMOTE="true", BUN_SAYS="0.9.0")
        self.assertRegex(out, r"session-start: bun +FAIL ")
        self.assertIn("bun 1.2.3 is not installed", out)
        self.assertTrue([call for call in self.ran() if call.startswith("curl")])

    def test_a_failed_step_says_what_to_do_and_the_rest_still_run(self) -> None:
        out = self.start(CLAUDE_CODE_REMOTE="true", MAKE_FAILS="back-pins back-install")
        self.assertRegex(out, r"session-start: backend +FAIL ")
        self.assertIn("run: make back-install", out)
        self.assertRegex(out, r"session-start: setup +ok ")
        self.assertIn("a step failed", out)


def matches(rule: str, command: str) -> bool:
    """Whether a `Bash(...)` permission rule covers `command`: anchored at both
    ends, `*` standing for anything, and a trailing ` *` also for nothing."""
    pattern = rule.removeprefix("Bash(").removesuffix(")")
    if pattern.endswith(" *") and command == pattern[:-2]:
        return True
    return re.fullmatch(re.escape(pattern).replace(r"\*", ".*"), command) is not None


# Every way to name `main`, or every branch at once, in a leased force-push.
ONTO_MAIN = (
    "origin main",
    "origin HEAD:main",
    "origin HEAD:refs/heads/main",
    "origin +main",
    "origin main --no-verify",
    "origin main feat/x",
    "-u origin feat/x:main",
    "origin --all",
    "--mirror origin",
)


def definition(name: str) -> str:
    """The text of the agent definition `name`."""
    return (CLAUDE / f"agents/{name}.md").read_text()


def fields(text: str) -> dict[str, str]:
    """An agent definition's front-matter fields."""
    return dict(line.split(": ", 1) for line in text.split("---\n")[1].splitlines())


# What a copy of an agent definition may change: what it is called and what runs it.
OWN_FIELDS = ("name", "description", "model")


def drift(base: str, copy: str) -> list[str]:
    """The fields, and the body, that `copy` changes of `base` beyond [`OWN_FIELDS`]."""
    old, new = fields(base), fields(copy)
    keys = sorted((old.keys() | new.keys()) - set(OWN_FIELDS))
    changed = [key for key in keys if old.get(key) != new.get(key)]
    body = base.split("---\n", 2)[2] != copy.split("---\n", 2)[2]
    return changed + (["the body"] if body else [])


class Wiring(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = json.loads((CLAUDE / "settings.json").read_text())
        self.allow = self.settings["permissions"]["allow"]
        self.deny = self.settings["permissions"]["deny"]

    def test_every_hook_settings_names_exists_and_runs(self) -> None:
        commands = [
            hook["command"]
            for entries in self.settings["hooks"].values()
            for entry in entries
            for hook in entry["hooks"]
        ]
        self.assertEqual(len(commands), 2)
        for command in commands:
            # As the shell reads it, in a project whose path has a space.
            script = f'CLAUDE_PROJECT_DIR="/a b"; printf %s {command}'
            said = subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=True)
            path = ROOT / Path(said.stdout).relative_to("/a b")
            self.assertTrue(path.is_file() and os.access(path, os.X_OK), command)

    def test_a_leased_force_push_of_a_branch_needs_no_prompt(self) -> None:
        for args in ("", " origin feat/137-agents-and-hooks", " -u origin fix/12-crash"):
            command = f"git push --force-with-lease{args}"
            with self.subTest(command):
                self.assertTrue(any(matches(rule, command) for rule in self.allow))
                self.assertFalse(any(matches(rule, command) for rule in self.deny))

    def test_a_force_push_that_names_main_is_denied(self) -> None:
        for args in ONTO_MAIN:
            command = f"git push --force-with-lease {args}"
            with self.subTest(command):
                self.assertTrue(any(matches(rule, command) for rule in self.deny))

    def test_each_agent_is_named_for_its_file(self) -> None:
        for path in sorted((CLAUDE / "agents").glob("*.md")):
            front = fields(path.read_text())
            self.assertEqual(front["name"], path.stem)
            self.assertTrue(front["description"].strip())

    def test_the_reviewer_has_no_tool_that_writes_a_file(self) -> None:
        front = (CLAUDE / "agents/reviewer.md").read_text().split("---\n")[1]
        (line,) = re.findall(r"(?m)^disallowedTools: (.*)$", front)
        self.assertLessEqual({"Edit", "Write", "NotebookEdit"}, set(line.split(", ")))
        self.assertRegex(front, r"(?m)^isolation: worktree$")

    def test_every_agent_a_skill_dispatches_is_defined(self) -> None:
        defined = {path.stem for path in (CLAUDE / "agents").glob("*.md")}
        for skill in sorted((CLAUDE / "skills").glob("*/SKILL.md")):
            named = set(re.findall(r'subagent_type: "([\w-]+)"', skill.read_text()))
            self.assertLessEqual(named - {"fork"}, defined, skill)
        self.assertEqual(defined, {"coder", "coder-sonnet", "reviewer", "merge-fixer"})

    def test_the_sonnet_coder_is_the_coder_on_sonnet(self) -> None:
        coder, sonnet = (definition(name) for name in ("coder", "coder-sonnet"))
        self.assertEqual(fields(sonnet)["model"], "sonnet")
        self.assertEqual(fields(coder)["model"], "opus")
        why = "coder-sonnet.md is coder.md but for name, description and model: edit both alike"
        self.assertEqual(drift(coder, sonnet), [], why)

    def test_drift_is_what_a_copy_changes_beyond_its_own_three_fields(self) -> None:
        coder = definition("coder")
        renamed = coder.replace("name: coder\n", "name: other\n").replace("model: opus", "model: x")
        self.assertEqual(drift(coder, renamed), [])
        self.assertEqual(drift(coder, coder.replace("Never merge", "Merge")), ["the body"])
        isolated = coder.replace("model: opus\n", "model: opus\nisolation: worktree\n")
        self.assertEqual(drift(coder, isolated), ["isolation"])

    def test_the_reviewer_stays_on_opus(self) -> None:
        # Whatever model the coder ran on, the review of its branch does not.
        self.assertEqual(fields(definition("reviewer"))["model"], "opus")


class NoAttribution(unittest.TestCase):
    def test_attribution_is_empty_in_the_object_form(self) -> None:
        # The object form: an older Claude Code rejects a bare `false` and skips
        # the whole file, hooks included.
        settings = json.loads((CLAUDE / "settings.json").read_text())
        self.assertEqual(settings["attribution"], {"commit": "", "pr": "", "sessionUrl": False})


if __name__ == "__main__":
    unittest.main()
