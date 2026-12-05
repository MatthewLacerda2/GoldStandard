# ---------------------------------------------------------------------------
# Merge queue  (tools/merge_queue/: its __init__.py docstring is the design)
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
# `make queue` merges cleared pull requests into main once CI really passed on
# their head: PRS="12 14" for those, or ARGS=--watch for the ones labelled
# `queue`; ARGS=--dry-run only reads; --for MINUTES bounds a watch (default 70).
# `make mergeable PR=12` asks the same questions read-only: may it merge now?
.PHONY: queue mergeable
queue:
	$(TOOLS_PYTHON) -m tools.merge_queue $(PRS) $(ARGS)

mergeable:
	$(TOOLS_PYTHON) -m tools.merge_queue --mergeable $(PR)
