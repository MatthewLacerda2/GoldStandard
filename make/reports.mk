# ---------------------------------------------------------------------------
# Developer reports  (run by hand; never a gate, never in CI or a batch)
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
# Where this repository's Claude Code tokens went since SINCE (YYYY-MM-DD, UTC;
# default 7 days ago): main session against subagents, by role and by model,
# and the context per merged pull request. It reads this machine's local
# transcripts only (no cloud session, no other machine, no plan limits), and
# asks GitHub through `gh` for what merged; ARGS=--no-prs skips that. No agent
# runs it during its work. `--help` says how it counts.
.PHONY: claude-usage
claude-usage:
	$(TOOLS_PYTHON) -m tools.claude_usage $(if $(SINCE),--since $(SINCE)) $(ARGS)

# ---------------------------------------------------------------------------
# Batch reports  (run by hand; read-only, not a gate, so not in `make check`)
# ---------------------------------------------------------------------------
# Every unticked item under a `## For a human` heading on a pull request
# merged since SINCE (ISO 8601, UTC), as Markdown to paste into a report, then
# the open issues carrying both `planning` and `human`. REST only, through `gh`.
.PHONY: checks
checks:
	@test -n "$(SINCE)" || { echo "checks: since when? e.g. make checks SINCE=2026-01-31T18:00:00Z (UTC)" >&2; exit 1; }
	@$(TOOLS_PYTHON) -m tools.human_checks --since "$(SINCE)"
