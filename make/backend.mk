# ---------------------------------------------------------------------------
# Backend gates  (run from backend/, driven by $(PYTHON))
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
.PHONY: back-pins back-lint back-deadcode back-build back-test back-install openapi back-mutate back-mutate-diff
# Every backend gate starts by checking that PYTHON's packages are the ones
# requirements*.txt pins: a venv made before a pin moved judges nothing. Once
# per make run, in well under a second.
back-pins:
	cd backend && $(PYTHON) tools/pins.py $(BACK_REQUIREMENTS)

back-lint back-deadcode back-build back-test: back-pins

back-lint:
	cd backend && $(PYTHON) -m ruff check .
	cd backend && $(PYTHON) -m ruff format --check .
	cd backend && $(PYTHON) tools/house_lint.py

# Code nothing calls, or only the tests do (vulture; the policy is in the
# tool's docstring).
back-deadcode:
	cd backend && $(PYTHON) -m tools.deadcode

# Imports the app (the build) and checks frontend/openapi.json, the contract
# the frontend's types are held to, against what its endpoints answer.
back-build:
	cd backend && $(PYTHON) -m tools.openapi_contract --check

# Regenerate frontend/openapi.json after a response or request model changes.
openapi:
	cd backend && $(PYTHON) -m tools.openapi_contract --write

back-test:
	cd backend && $(PYTHON) -m pytest

# Mutation testing (backend/CLAUDE.md, "Mutation testing"). The mutants run
# locally only, never in `backend`, `check` or CI: a signal for whoever runs
# it, needing minutes and Postgres.
# ONLY="<mutant-name glob> ..." for what you changed, ALL=1 for the whole scope;
# a bare run refuses. Each name is single-quoted: unquoted, the shell in
# backend/ would expand `utils*` to `utils`, which matches no mutant.
back-mutate:
	cd backend && $(PYTHON) -m tools.mutate $(if $(ALL),--all) $(foreach name,$(ONLY),'$(name)')

# The functions this branch changed, in the files mutmut mutates: the run, then
# what it found, printed. NO_RUN=1 prints it from the results in backend/mutants/.
back-mutate-diff:
	cd backend && $(PYTHON) -m tools.mutate_diff $(if $(NO_RUN),--no-run)

back-install:
	cd backend && $(VENV_PYTHON) -m venv --clear .venv
	cd backend && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
