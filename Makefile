# Single task runner. CI invokes these exact targets so local and CI never drift.
# This file sets the variables more than one part reads and the aggregate
# gates; every other target lives in make/, one file per area, each opening
# with what it holds. A new tool or report is a new file there, so two
# branches adding one do not edit the same lines.
#
# The backend gates run with backend/'s venv once `make back-install` has made
# it, else python3.14; PYTHON is relative to backend/, where they run. Every
# backend target, the pre-commit hook and `make regression` read this one
# default. CI has no venv and passes PYTHON=python. `make back-install` builds
# the venv with VENV_PYTHON, never with the venv itself, so it can always
# rebuild a broken one.

PYTHON ?= $(if $(wildcard backend/.venv/bin/python),.venv/bin/python,python3.14)
VENV_PYTHON ?= python3.14
BUN    ?= bun
# tools/ code is stdlib-only, so it runs on a plain interpreter of its own
# (PYTHON may be a path relative to backend/), and docs-lint and the tools
# tests need nothing installed.
TOOLS_PYTHON ?= python3.14
# Linting tools/ does need ruff, and it is the backend's: the version pinned in
# backend/requirements-dev.txt and the rules in backend/pyproject.toml, so the
# two cannot disagree. Locally it is the backend venv's (`make back-install`),
# and tools-lint fails if that venv has drifted from the pin; CI installs the
# same pin and passes RUFF=ruff. The backend's file and test length limits
# reach tools/ the same way: house_lint.py's length rules, run on tools/.
RUFF ?= backend/.venv/bin/ruff
RUFF_PIN := $(shell sed -n 's/^ruff==//p' backend/requirements-dev.txt)
# What tools-lint reads outside tools/: the pre-commit hook counts these as
# part of tools/, so a change to them lints tools/ and an unstaged one is refused.
TOOLS_LINT_READS := backend/requirements-dev.txt backend/pyproject.toml backend/tools/house_lint.py

# The requirement files back-pins checks, which make regression checks too.
BACK_REQUIREMENTS := requirements.txt requirements-dev.txt

.DEFAULT_GOAL := check

# ---------------------------------------------------------------------------
# Aggregate gates
# ---------------------------------------------------------------------------
.PHONY: check backend frontend tools
check: tools backend frontend

backend: back-lint back-deadcode back-build back-test
frontend: front-lint front-deadcode front-build front-test front-contract

# CI runs this on every change, Markdown-only ones included, so a check that
# reads the docs belongs here, as a target `tools` lists beside `docs-lint`.
# docs-lint goes first: it needs nothing installed, so a docs-only change gets
# its verdict even where tools-lint has no ruff to run.
tools: docs-lint tools-lint
	$(TOOLS_PYTHON) -m unittest discover --start-directory tools/tests --top-level-directory .
	$(TOOLS_PYTHON) -m tools.markers
	$(TOOLS_PYTHON) -m tools.layer_reads
	$(TOOLS_PYTHON) -m tools.makefiles

# Every make/*.mk, found from this file's own folder, so a run of this file
# from another folder (make -f, as the merge driver's tests run setup) finds
# them too; under make -f, a path with a space is not supported. Each must be
# committed, and this file holds only check and what it runs (tools/makefiles.py).
include $(dir $(lastword $(MAKEFILE_LIST)))make/*.mk
