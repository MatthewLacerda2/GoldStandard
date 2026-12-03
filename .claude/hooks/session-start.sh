#!/usr/bin/env bash
# Readies a fresh cloud container so the gates run at once.
#
# Claude Code runs this at the start of every session (`.claude/settings.json`).
# On a developer's machine it does nothing: that machine is already set up, and
# what it has installed is the developer's. In a cloud container
# (`CLAUDE_CODE_REMOTE=true`) it does, the same way every time, what README's
# *Getting started* asks of a new clone.
#
# Three properties, all load-bearing:
#
# - Idempotent. Every step checks before it acts, so a resumed session, or a
#   second run by hand, costs seconds and changes nothing.
# - Best-effort. A step that fails prints what to do instead and the next one
#   runs; the hook always exits 0. The gate that needs the tool says so itself.
# - Timed. Each line carries how long its step took, so a slow container is
#   diagnosable from the session log.
#
# Run it by hand as a fresh container would:
#   CLAUDE_CODE_REMOTE=true CLAUDE_PROJECT_DIR=$PWD .claude/hooks/session-start.sh

set -u

[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

BUN_BIN="${BUN_INSTALL:-$HOME/.bun}/bin"
failed=0

# `step NAME FUNCTION`: run it, time it, and on failure say so without stopping.
step() {
    local start=$SECONDS out
    if out=$("$2" 2>&1); then
        printf 'session-start: %-9s ok   %3ss  %s\n' "$1" $((SECONDS - start)) "${out##*$'\n'}"
    else
        failed=1
        printf 'session-start: %-9s FAIL %3ss\n%s\n' "$1" $((SECONDS - start)) "$out"
    fi
}

# Exported for every later Bash call, through the file Claude Code sources after
# this hook. Run by hand there is no such file, so the lines are printed at the
# end instead, for the caller to run.
ENV_FILE=${CLAUDE_ENV_FILE:-$(mktemp)}
export_var() {
    grep -qxF "export $1=$2" "$ENV_FILE" 2>/dev/null || echo "export $1=$2" >> "$ENV_FILE"
    echo "$1=$2"
}

fresh_main() {
    # The container's clone can be a cached snapshot, so a branch cut from its
    # `origin/main` starts stale. Fetch the real one, and fast-forward a clean
    # checkout that has no commits of its own. A resumed branch with work on it
    # is left alone; the line says how far behind its base is.
    # The refspec is spelled out: a single-branch clone of another branch has
    # no `origin/main` for a plain `git fetch origin main` to move.
    git fetch --quiet origin +refs/heads/main:refs/remotes/origin/main \
        || { echo "run: git fetch origin main"; return 1; }
    if [ -z "$(git status --porcelain)" ] && git merge-base --is-ancestor HEAD origin/main; then
        git merge --ff-only --quiet origin/main || return 1
    fi
    echo "origin/main $(git rev-parse --short origin/main); HEAD $(git rev-list --count HEAD..origin/main) behind"
}

backend() {
    # backend/.venv on the pins of requirements*.txt, which is also where
    # tools-lint and the format hook find ruff. `back-pins` is the gates' own
    # check, so a venv it accepts is left as it is.
    command -v python3.14 >/dev/null || { echo "python3.14 is not installed: the backend and tools gates need it"; return 1; }
    if [ -x backend/.venv/bin/python ] && make -s back-pins PYTHON=.venv/bin/python >/dev/null 2>&1; then
        echo "backend/.venv on its pins"
        return
    fi
    make -s back-install >/dev/null || { echo "run: make back-install"; return 1; }
    echo "backend/.venv installed"
}

bun_pin() {
    # The bun `frontend/package.json` pins (`packageManager`), as CI installs it.
    local pin
    pin=$(sed -n 's/.*"packageManager": *"bun@\([^"]*\)".*/\1/p' frontend/package.json)
    [ -n "$pin" ] || { echo "frontend/package.json names no bun version"; return 1; }
    # Where the installer puts it, which a fresh shell's PATH may not have yet:
    # looked in first, so a resumed session does not download it again.
    case ":$PATH:" in
        *":$BUN_BIN:"*) ;;
        *) PATH="$BUN_BIN:$PATH"; export_var PATH "$BUN_BIN:\$PATH" >/dev/null ;;
    esac
    if [ "$(bun --version 2>/dev/null)" != "$pin" ]; then
        local script
        script=$(curl -fsSL https://bun.sh/install) && bash -s "bun-v$pin" <<<"$script" >/dev/null 2>&1
    fi
    # Judged by the result, not by the installer's exit status.
    [ "$(bun --version 2>/dev/null)" = "$pin" ] \
        || { echo "bun $pin is not installed: https://bun.sh/docs/installation"; return 1; }
    echo "bun $pin"
}

frontend() {
    command -v bun >/dev/null || { echo "bun is missing (the step above): then make front-install"; return 1; }
    (cd frontend && bun install --frozen-lockfile >/dev/null) || { echo "run: make front-install"; return 1; }
    echo "frontend/node_modules on the lockfile"
}

setup() {
    # The pre-commit hook and the merge drivers (`make setup`, once per clone).
    make -s setup >/dev/null || { echo "run: make setup"; return 1; }
    echo "git hooks and merge drivers"
}

postgres() {
    # Never started here (CLAUDE.md, *Server-start guardrails*): only reported,
    # so a red `back-test` is read for what it is.
    if (exec 3<>/dev/tcp/127.0.0.1/5432) 2>/dev/null; then
        echo "postgres answers on :5432"
    else
        echo "nothing on :5432: back-test cannot run here; name it in the pull request (ci-merge)"
    fi
}

step main fresh_main
step backend backend
step bun bun_pin
case ":$PATH:" in *":$BUN_BIN:"*) ;; *) PATH="$BUN_BIN:$PATH" ;; esac  # for the steps below
step frontend frontend
step setup setup
step postgres postgres
echo "session-start: backend gates run with the venv: make backend PYTHON=.venv/bin/python"

if [ -z "${CLAUDE_ENV_FILE:-}" ]; then
    if [ -s "$ENV_FILE" ]; then
        echo "session-start: not run by Claude Code, so export these yourself:"
        cat "$ENV_FILE"
    fi
    rm -f "$ENV_FILE"
fi
[ "$failed" -eq 0 ] || echo "session-start: a step failed -- the lines above say what to do; nothing else was skipped."
exit 0
