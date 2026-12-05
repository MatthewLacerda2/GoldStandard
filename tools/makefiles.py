"""`make/`: what the root `Makefile` includes is committed, and laid out as it says.

The root `Makefile` holds the variables more than one file reads and the
aggregate gates; every other target lives in a `make/*.mk` file of its area,
which the root includes by a glob. Three things hold that layout:

- **Every `make/*.mk` on disk is tracked by git.** The glob includes whatever
  is there, so an untracked file (a stray copy, or one not added yet) changes
  what the local gates run, and can redefine a gate with only a warning, while
  CI runs what is committed.
- **The root `Makefile` defines no target but `check` and what `check` runs**
  (special targets such as `.PHONY` aside).
- **Every `make/*.mk` opens with a comment line**: what the file holds.

There is no inline exception: an untracked include or a stray target in the
root has no reason to stay.

    python3.14 -m tools.makefiles   # from the root; exit 1 on a finding
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools.docs_lint.named_paths import makefile_targets

ROOT = Path(__file__).resolve().parent.parent
_CHECK = re.compile(r"^check:([^=\n]*)$", re.MULTILINE)


def _tracked(root: Path) -> set[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", "make"], cwd=root, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return {path for path in listing.split("\0") if path}


def findings(root: Path) -> list[str]:
    """What breaks the layout under `root`, one message each."""
    found: list[str] = []
    tracked = _tracked(root)
    for file in sorted((root / "make").glob("*.mk")):
        path = file.relative_to(root).as_posix()
        if path not in tracked:
            found.append(
                f"{path}: not tracked by git, yet the Makefile includes it, so the local "
                "gates run what CI does not: commit it (git add is enough) or delete it"
            )
        elif not file.read_text(encoding="utf-8").startswith("#"):
            found.append(f"{path}: does not open with a comment line: say what the file holds")
    makefile = (root / "Makefile").read_text(encoding="utf-8")
    check = _CHECK.search(makefile)
    aggregates = {"check", *(check.group(1).split() if check else ())}
    for target in sorted(makefile_targets(makefile) - aggregates):
        if not target.startswith("."):
            found.append(
                f"Makefile: defines `{target}`, which is not `check` or what it runs: "
                "move it to the make/*.mk of its area"
            )
    return found


def main() -> int:
    found = findings(ROOT)
    print("\n".join(found) or "makefiles: clean")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
