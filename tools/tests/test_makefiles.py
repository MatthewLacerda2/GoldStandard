"""`tools/makefiles.py`: the root Makefile's includes are committed and laid out."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.makefiles import findings

MAKEFILE = ".PHONY: check tools\ncheck: tools\ntools: docs-lint\n\techo\nX := 1\n"
PART = "# Docs.\n.PHONY: docs-lint\ndocs-lint:\n\techo\n"


class Layout(unittest.TestCase):
    def setUp(self) -> None:
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.write("Makefile", MAKEFILE)
        self.write("make/docs.mk", PART)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(exist_ok=True)
        (self.root / path).write_text(text)

    def test_a_tracked_layout_passes(self) -> None:
        self.assertEqual(findings(self.root), [])

    def test_an_untracked_include_is_flagged(self) -> None:
        self.write("make/zz.mk", "# Stray.\nback-test:\n\ttrue\n")
        [finding] = findings(self.root)
        self.assertTrue(finding.startswith("make/zz.mk: not tracked by git"), finding)
        self.assertIn("commit it", finding)

    def test_a_part_without_its_opening_comment_is_flagged(self) -> None:
        self.write("make/docs.mk", PART.removeprefix("# Docs.\n"))
        self.assertEqual(
            findings(self.root),
            ["make/docs.mk: does not open with a comment line: say what the file holds"],
        )

    def test_the_root_defines_only_check_and_what_it_runs(self) -> None:
        self.write("Makefile", MAKEFILE + "queue:\n\techo\n")
        [finding] = findings(self.root)
        self.assertTrue(finding.startswith("Makefile: defines `queue`"), finding)


if __name__ == "__main__":
    unittest.main()
