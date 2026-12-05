# ---------------------------------------------------------------------------
# Clone setup and the pre-commit hook  (`make setup` once per clone)
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
# Settings in the repository config, so they cover every worktree of the
# clone at once. The hooks path replaces any set before, which also stops
# hooks kept in .git/hooks from running. The path is relative to each
# worktree, so a worktree on a branch that predates .githooks/ runs no hook at
# all. The merge drivers `.gitattributes` names are defined here too: git runs
# only a driver its config defines (frontend/scripts/merge-driver.sh).
.PHONY: setup pre-commit-scope pre-commit pre-commit-back pre-commit-front pre-commit-tools
.PHONY: back-fix front-fix tools-fix
setup:
	git config core.hooksPath .githooks
	@echo "setup: each commit and merge now runs 'make pre-commit' (.githooks/), in every worktree of this clone."
	@echo "setup: hooks in .git/hooks no longer run, and a branch without .githooks/ runs none."
	@echo "setup: to commit work in progress anyway, use 'git commit --no-verify'."
	sh frontend/scripts/merge-driver.sh install
	@echo "setup: merges and rebases now settle locale JSON, openapi.json, routeTree.gen.ts and the house-rule registries (.gitattributes)."

# The layers the index changes, as one loop: the hook reads it through
# `pre-commit-scope`, and a `make pre-commit` by hand reads it here. tools/ is
# not a layer, but it has a lint gate of its own and is held the same way, over
# every path that lint reads. `layer_paths` sets p to the paths of layer l.
layer_paths = case $$l in tools) p="tools $(TOOLS_LINT_READS)";; *) p=$$l;; esac
staged_layers = for l in backend frontend tools; do $(layer_paths); git diff --cached --quiet -- $$p || echo $$l; done
STAGED_LAYERS ?= $(shell $(staged_layers))

# The hook runs this while git's environment still points at the index being
# committed, and passes what it prints to `pre-commit`. The lint gates read the
# working tree, so a touched layer whose files on disk are not what the commit
# lands is refused: lint would judge something other than the commit. That is
# an unstaged edit, an untracked file, or, under `git commit <path>`, a staged
# file the pathspec leaves out.
pre-commit-scope:
	@layers="$(STAGED_LAYERS)"; for l in $$layers; do $(layer_paths); \
		if ! git diff --quiet -- $$p || [ -n "$$(git ls-files --others --exclude-standard -- $$p)" ]; then \
			echo "pre-commit: $$l lint would read changes that are not part of this commit (it reads the files on disk):" >&2; \
			git diff --name-only -- $$p | sed 's/^/pre-commit:   /' >&2; \
			git ls-files --others --exclude-standard -- $$p | sed 's/^/pre-commit:   /' >&2; \
			echo "pre-commit: stage what belongs and commit without a path, or unstage the rest and set it" >&2; \
			echo "pre-commit: aside: git stash push --keep-index --include-untracked" >&2; \
			exit 1; \
		fi; \
	done; echo $$layers

# What .githooks/pre-commit runs: each touched layer's lint gate, never its
# tests or build. A layer the commit does not touch is skipped and says so; a
# touched one whose tools are not installed fails rather than passing unchecked.
# A fast check that reads the whole repository joins the prerequisites here.
# docs-lint is one: it reads the docs on disk, which pre-commit-scope does not
# compare with the index.
pre-commit: docs-lint pre-commit-back pre-commit-front pre-commit-tools
	@echo "pre-commit: ok"

# A touched layer's tools are checked against their pins first (back-pins,
# tools-ruff), which also catches tools that are not installed at all.
pre-commit-back:
	@if [ -z "$(filter backend,$(STAGED_LAYERS))" ]; then \
		echo "pre-commit: backend skipped, nothing staged under backend/."; \
	elif ! (cd backend && command -v $(PYTHON)) >/dev/null 2>&1; then \
		echo "pre-commit: no interpreter at PYTHON=$(PYTHON) (run from backend/): run 'make back-install'."; \
		exit 1; \
	elif ! pins="$$($(MAKE) -s --no-print-directory back-pins 2>&1)"; then \
		echo "$$pins" | sed 's/^/pre-commit: /'; \
		exit 1; \
	elif ! $(MAKE) --no-print-directory back-lint; then \
		echo "pre-commit: backend lint failed. Fix: make back-fix PYTHON=$(PYTHON) (file and test length by hand)."; \
		exit 1; \
	fi

pre-commit-front:
	@if [ -z "$(filter frontend,$(STAGED_LAYERS))" ]; then \
		echo "pre-commit: frontend skipped, nothing staged under frontend/."; \
	elif ! command -v $(BUN) >/dev/null 2>&1 || [ ! -x frontend/node_modules/.bin/eslint ]; then \
		echo "pre-commit: no $(BUN) on PATH, or frontend/node_modules missing: install Bun, then 'make front-install'."; \
		exit 1; \
	elif ! $(MAKE) --no-print-directory front-lint; then \
		echo "pre-commit: frontend lint failed. Fix: make front-fix (type errors by hand)."; \
		exit 1; \
	fi

pre-commit-tools:
	@if [ -z "$(filter tools,$(STAGED_LAYERS))" ]; then \
		echo "pre-commit: tools skipped, nothing staged under tools/."; \
	elif ! ruff="$$($(MAKE) -s --no-print-directory tools-ruff 2>&1)"; then \
		echo "$$ruff" | sed 's/^/pre-commit: /'; \
		exit 1; \
	elif ! $(MAKE) --no-print-directory tools-lint; then \
		echo "pre-commit: tools lint failed. Fix: make tools-fix (file and test length by hand)."; \
		exit 1; \
	fi

# What a failed lint points at. Every fixer runs even when one leaves errors
# behind, the formatter last, and the target fails if a fixer left errors.
# House-lint findings and type errors are not theirs: those are fixed by hand.
# A fixer off its pin would rewrite code into a shape the pinned lint rejects.
back-fix: back-pins
	cd backend && { $(PYTHON) -m ruff check --fix .; s=$$?; $(PYTHON) -m ruff format . && exit $$s; }

front-fix:
	cd frontend && { $(BUN) run eslint --fix .; s=$$?; $(BUN) run prettier --write . && exit $$s; }

tools-fix: tools-ruff
	{ $(RUFF) check --fix --config backend/pyproject.toml tools; s=$$?; \
		$(RUFF) format --config backend/pyproject.toml tools && exit $$s; }
