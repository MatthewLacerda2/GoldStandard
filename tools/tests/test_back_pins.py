"""Every backend gate starts by checking the venv against its pins, and the
venv is what they run with unless PYTHON says otherwise.

`backend/tools/pins.py` does the comparing, and the backend's own tests cover
it. These hold the Makefile to running it first, on every requirement file.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def dry_run(goal: str) -> list[str]:
    """The commands `make <goal>` would run, without running them."""
    cmd = ["make", "-n", "--no-print-directory", goal, "PYTHON=python"]
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS")}
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return done.stdout.splitlines()


class BackendPins(unittest.TestCase):
    def test_every_requirement_file_is_checked(self) -> None:
        recipe = dry_run("back-pins")[0] + " "
        for path in sorted((ROOT / "backend").glob("requirements*.txt")):
            self.assertIn(f" {path.name} ", recipe)

    def test_each_backend_gate_checks_the_pins_first_and_once(self) -> None:
        for goal in ("backend", "back-lint", "back-build", "back-test"):
            with self.subTest(goal):
                commands = dry_run(goal)
                self.assertIn("tools/pins.py", commands[0])
                self.assertEqual(sum("tools/pins.py" in c for c in commands), 1)


class DefaultInterpreter(unittest.TestCase):
    """With no PYTHON given, the backend targets and `make regression` (the
    pre-commit hook's is `test_pre_commit.py`'s) take backend/'s venv once
    `make back-install` has made it, else python3.14."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="back-python-"))
        self.addCleanup(shutil.rmtree, self.root)
        shutil.copy(ROOT / "Makefile", self.root)
        shutil.copytree(ROOT / "make", self.root / "make")
        (self.root / "backend").mkdir()

    def commands(self, *goal: str) -> str:
        unset = ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "PYTHON")
        env = {k: v for k, v in os.environ.items() if k not in unset}
        cmd = ["make", "-n", "--no-print-directory", *goal]
        done = subprocess.run(cmd, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def assert_run_with(self, python: str) -> None:
        for goal in ("back-lint", "back-test", "back-fix"):
            with self.subTest(goal, python=python):
                self.assertIn(f" {python} -m ", self.commands(goal))
        self.assertIn(f"--python {python} ", self.commands("regression", "BASE=x"))

    def test_back_install_never_builds_the_venv_with_itself(self) -> None:
        # A venv whose interpreter is gone (a dangling link) is rebuilt, not reused.
        venv = self.root / "backend/.venv/bin/python"
        venv.parent.mkdir(parents=True)
        venv.symlink_to(self.root / "gone")
        self.assertIn(
            "cd backend && python3.14 -m venv --clear .venv", self.commands("back-install")
        )

    def test_python3_14_without_a_venv_and_the_venv_once_there_is_one(self) -> None:
        self.assert_run_with("python3.14")
        venv = self.root / "backend/.venv/bin/python"
        venv.parent.mkdir(parents=True)
        venv.touch()
        self.assert_run_with(".venv/bin/python")


if __name__ == "__main__":
    unittest.main()
