# ---------------------------------------------------------------------------
# Repository tools  (tools/: stdlib-only Python serving the whole repo)
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
.PHONY: tools-lint tools-ruff docs-lint
tools-lint: tools-ruff
	$(RUFF) check --config backend/pyproject.toml tools
	$(RUFF) format --check --config backend/pyproject.toml tools
	$(TOOLS_PYTHON) backend/tools/house_lint.py --lengths tools

# The ruff tools-lint runs is the pinned one.
tools-ruff:
	@found="$$($(RUFF) --version 2>/dev/null)"; [ "$$found" = "ruff $(RUFF_PIN)" ] || { \
		echo "tools-ruff: $(RUFF) is '$${found:-missing}', the pin is ruff $(RUFF_PIN): run make back-install"; exit 1; }

# The size and shape of what an agent loads (CLAUDE.md files and skills), and
# that the paths and make targets the docs and comments name exist.
docs-lint:
	$(TOOLS_PYTHON) -m tools.docs_lint
