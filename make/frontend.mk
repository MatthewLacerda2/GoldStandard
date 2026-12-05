# ---------------------------------------------------------------------------
# Frontend gates  (run from frontend/, driven by $(BUN))
# ---------------------------------------------------------------------------
# Included by the root Makefile, which sets the variables more than one file reads.
.PHONY: front-lint front-deadcode front-build front-test front-contract front-install
front-lint:
	cd frontend && $(BUN) run check

# Files, exports and dependencies nothing uses, or only tests use (knip,
# knip.ts, run with and without the tests), locale keys nothing reads, and
# keys the code or another locale has that a locale lacks
# (scripts/check-deadcode.ts runs every part).
front-deadcode:
	cd frontend && $(BUN) run deadcode

front-build:
	cd frontend && $(BUN) run build

front-test:
	cd frontend && $(BUN) run test

# The frontend's types against frontend/openapi.json, answers and request
# bodies: fields unread, undeclared, unsent or phantom, values mismatched (a
# kind, a scalar type, null, a required body field left optional), and
# requests it cannot pair with an endpoint.
front-contract:
	cd frontend && $(BUN) run contract

front-install:
	cd frontend && $(BUN) install
