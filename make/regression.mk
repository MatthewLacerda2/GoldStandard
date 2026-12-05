# ---------------------------------------------------------------------------
# Regression check  (CI's `regression` job, from this checkout; not a gate)
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
# A bug fix's changed tests, laid over its base in a scratch worktree (removed
# afterwards, with its test database) and run there: at least one must fail.
# PR=N reads what it owes (what its description, title and commit messages
# close) and takes the base this branch left;
# BASE=<sha> names the base, and alone runs the changed tests on it whatever
# they fix. It judges the head commit, so commit first. Backend tests run with
# $(PYTHON) as the backend gates take it (relative to backend/); an
# interpreter off the pins (back-pins) refuses the run. They reach the
# database `make back-test` does (DATABASE_URL, or backend/.env, which is
# copied over); frontend tests install the base's packages. CI runs the two
# steps apart, setting up only what `plan` asks for in between:
# `regression-plan PR=N BASE=<sha>`, then `regression-run BASE=<sha>`.
.PHONY: regression regression-plan regression-run
REGRESSION := $(TOOLS_PYTHON) tools/regression.py
REGRESSION_TOOLS := $(if $(strip $(PYTHON)),--python $(PYTHON)) \
	$(foreach file,$(BACK_REQUIREMENTS),--requirement $(file)) --bun $(BUN)
regression:
	$(REGRESSION) check $(if $(PR),--pr $(PR)) $(if $(BASE),--base $(BASE)) $(REGRESSION_TOOLS)

regression-plan:
	$(REGRESSION) plan --pr $(PR) --base $(BASE)

regression-run:
	$(REGRESSION) run --base $(BASE) $(REGRESSION_TOOLS)
