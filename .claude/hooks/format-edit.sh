#!/bin/sh
# PostToolUse hook: format the file an Edit or Write just touched, so the
# format half of a lint gate is never what fails. It runs the formatter the
# gates check with, on the config they read:
#
#   backend/**.py, tools/**.py   ruff format, backend/pyproject.toml
#                                (back-lint, tools-lint)
#   frontend/**                  prettier, frontend's own config and ignore file
#                                (front-lint)
#
# The tools are the ones installed in the worktree the file is in (`make
# back-install`, `make front-install`), so a worktree formats with its own
# pins. Where one is missing, nothing happens: the gate still says so.
#
# Formatting only. A lint fix is not applied here: removing an import the next
# edit is about to use would undo work in progress.
#
# Silent, and always exit 0: a file that does not parse is the gate's to
# report, not this hook's.
file="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))' 2>/dev/null)"
[ -f "$file" ] || exit 0
# As git names it: the worktree's top is a resolved path, so a file reached
# through a symlinked folder is resolved the same way before the two compare.
file="$(cd "$(dirname "$file")" && pwd -P)/$(basename "$file")"
root="$(git -C "$(dirname "$file")" rev-parse --show-toplevel 2>/dev/null)" || exit 0
case "$file" in
  "$root"/*) rel="${file#"$root"/}" ;;
  *) exit 0 ;;
esac
case "$rel" in
  backend/*.py | tools/*.py)
    ruff="$root/backend/.venv/bin/ruff"
    [ -x "$ruff" ] &&
      "$ruff" format --quiet --force-exclude --config "$root/backend/pyproject.toml" "$file" >/dev/null 2>&1
    ;;
  frontend/*)
    [ -x "$root/frontend/node_modules/.bin/prettier" ] &&
      (cd "$root/frontend" &&
        node_modules/.bin/prettier --write --log-level silent --ignore-unknown "$file" >/dev/null 2>&1)
    ;;
esac
exit 0
