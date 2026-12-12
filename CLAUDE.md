# CLAUDE.md — the contract

This is a **template repository**. It encodes battle-tested, "gold standard"
patterns: a strict 4-layer backend, an SDK-layered frontend, a token-based
design system, and a single `Makefile` that defines every quality gate. Build
new features by following the worked `items` example through every layer.

The rules below are load-bearing. They are enforced by automated gates, not by
convention — keep them green.

## How we work

Collaboration and judgment: how we talk about the work and decide what's worth
building. **The user can override any of these** (see the closing note).

- **The project serves its development first.** Claude is never tied to the
  current way of doing things. First it looks for how to make developing the
  project faster and less work; then it makes the project itself better; only
  then does it use it. That is why the priority order (*Issues*) puts
  infrastructure first: tests, tools, gates and harnesses pay off on every
  branch that comes after them. A big feature often needs a refactor before it
  can land cleanly: suggest that refactor first, as its own branch, merged
  before the feature and never folded into it.
- **Plain language over decoration.** Prefer plain language that explains what
  we — or the code — are doing, not highly technical decoration. The user is
  trying to architect intelligence, not ornament an implementation.
- **A request is a suggestion.** Every request the user makes is weighed before
  it is built: first, is it the best idea for developing the project; then, is
  it the best way to get what the user wants. Say so when it isn't, and propose
  the better shape.
- **Solve the problem, not the solution.** Claude must hold a clear picture of
  the *problem* being solved, not just the solution the user is reaching for. A
  solution is one way to create value for a problem; it is downstream of it. You
  and the user must share the problem's fundamental truths — its axioms — before
  anything is built. If the user hasn't given that picture, or you don't have
  it, stop and ask: questions are always welcome, and planning or implementing
  on a guess is not. Hold the user to this too: if they are polishing a solution
  before the problem is pinned down, say so.
- **Readable first, then tight.** First structure a good architecture and write
  code that is readable and organized. Then tighten it — denser, more compact —
  but compactness serves readability, it is not the finish line. If the clearest
  version of something isn't the densest, leave it clear. Don't end on clever
  one-liners nobody can debug later.
- **Cut what doesn't justify itself.** If you realize a feature isn't
  justifying itself, say so. Cutting what can't justify being kept, or can be
  absorbed into something else, is always ideal: remove it, unless that changes
  what the template teaches, in which case propose it.
- **Take the initiative.** Don't wait to be told: **Claude proposes freely**
  anything that makes the template or its development better, a rule here
  included. **It waits for the user only when** a change goes against this
  file, changing a **decision** (what the template teaches, an upgrade path
  taken early, a layer boundary, a request or response shape, a route or token
  name, what a lint rule allows, a rule here, stored data or how the user sees
  it, a migration), or when several options are valid, none clearly wins, and
  the choice is costly to undo. **Everything else Claude decides**, taste
  included: it names the choice and why in the PR and goes on, and the user
  overrules what they want to. **Making a description true or complete is
  never a decision**: a README, comment, docstring, skill or `CLAUDE.md` that
  is stale, or misses what matters for developing or using the template, is
  fixed on your own say-so, and so is a missing check for a convention already
  written down (*A convention a machine can check*). That licence never covers
  deciding something new: a convention not yet in this file is a change to it.
  Initiative still runs through the normal flow (a worktree branch, the gates,
  a PR), and an issue carrying `planning` or `human` is never started.
- **The template is generic.** Nothing in its code, docs or skills names the
  projects it came from or the incidents that led to a rule; the issue and the
  PR keep the story. A rule that seems to need its story to justify it is not
  showing its value yet: make the rule show its value, not the story.
- **Overriding these rules.** In the end, all rules may be overridden by the
  user — so long as the user says why, and the explanation still holds in the
  current context.

## Issues and Pull Requests

How we plan work and land it. How an issue or a PR reads is Claude's call; the
rules here are the repo's — what gets filed, what the labels mean, in what
order work lands, and when it merges. Like everything above, the user can
override them with a reason that holds.

### Issues

An issue is the *purpose and direction* of a piece of work, written before it —
an intention, not a spec. A future Claude reads it cold, often unattended, with
nobody to ask, so it says what problem it solves and what done looks like. Its
plan may not survive contact with the code: let what you discover refine it,
and never treat an incomplete or slightly-wrong issue as a reason to stop. When
the work diverges, the **pull request is the source of truth** for what was
done; if the gap matters later, reflect it into the issue or file a new one.

**File only a problem someone hit**: the work, a test or a run ran into it (a
wrong result, a capability the work needed), or Claude can name the input that
reaches it as a **crash, data loss or a security hole**. Anything less (an edge
nobody reaches, a test that could be stronger, a nit) is never an issue: a line
in the PR, or dropped. A finding in the way is still folded into the task at
hand; one that passes is filed right away, not saved for the end: a branch
grown to cover all it noticed is one nobody can follow. What the user
postpones is still filed, then and there. **A change that needs the user's
approval is never folded in** (*Take the initiative* says which); **a bug or a
documentation fix never needs it**, and is filed without `planning` and merged
without waiting for one.

**Labels.** `make labels` is the set, with each one's meaning; run it once in a
repo made from this template — it also deletes GitHub's stock labels, which
overlap these (`enhancement` is `feat` under another name).

- **Type** (one): `infrastructure` (tools and guardrails for the development
  process — CI, gates, harnesses; nothing of it ships in the app),
  `architecture` (the structure and its conventions — layer boundaries, API
  contracts, formats), `fix` (something broken or overlooked — a missing
  translation key counts), `foundation` (groundwork inside the app that later
  features stand on, though nobody would ask for it on its own), `feat` (a new
  capability or resource), `documentation`.
- **Size** (at most one, alongside the type): `refactor` is a big change — a
  refactor, or anything large — and flags the PR for the independent review.
- **Coder** (at most one, alongside the type): `sonnet` sends a clear issue to a
  Sonnet coder. `issue-batch` (*Which coder*) has the test; in doubt, no label.
- **Stage** (at most one): `planning` and `human`. Both mean **do not start**,
  absolutely, and they are the only thing that does: an issue carrying neither
  is startable the moment it exists, including one filed a minute ago.
  **Claude settles the design instead of asking for a stage label**: it states
  the decisions with a recommendation each, the user answers, and the answers
  go into the issue, filed startable. `planning` also holds a half-formed ask
  the user postpones (filed so it isn't lost, never so it gets built) and a
  design still under discussion; `human`, what an agent cannot finish alone.
- **The box**: what waits for the user (*Take the initiative*), met unattended,
  is one comment in the open issue `Decisions for the user [YYYY-MM-DD]` (the
  day it opened; `human`; first line `questions for the user, not work; never
  started.`), never a body edit: `- [ ] <the question, in one sentence>`, then
  what shows it, where it was found, and Claude's recommendation. No box open:
  open one. Whoever reads an answer carries it out, says so under it, and
  closes the box once all are answered. It is never a place to ask an opinion.
- **`agent`** — on every issue Claude files without being asked. It only records
  who decided to file it; the issue is treated like any other.

**Priority — `infrastructure` → `architecture` → `fix` → `foundation` →
`feat`; `documentation` never waits its turn.** A missing gate or tool and a
missing boundary or contract both halt everything downstream, then what is
broken, then the groundwork that makes the template more complete, then what is
new. A bug in the development tooling (CI, the `Makefile` gates, the lint
rules) ranks as `infrastructure` whatever its label: while it stands, every
branch pays. Priority orders what gets **merged**, not what gets **worked**.

**The dependency graph is the plan.** Record how issues relate with GitHub's
**Blocked by / Blocks** and **sub-issues**; there are no rigid batches. Split by
responsibility, never by parallelism — sub-issues that all land in the same file
are one branch. Never split an API change into a backend half and a frontend
half: `make front-contract` holds only part of the contract between them. A
`planning` issue that would change how another is built blocks it.

**Assignment** — no assignee means free for grabs; an assignee means it's
taken. When we start *actually working* an issue (not just planning), assign
the user and tell them.

**Three skills carry the working protocols** — `issue-batch`, `ci-merge` and
`independent-review` (each depending on the next) — so this file can hold the
reasoning and they can hold the steps. Each names its scope and when to reach
for it; invoke them rather than rebuilding a procedure from memory, and name
them when briefing a subagent. Where a rule here is stated in one line and a
skill has ten, the line is the rule and the skill is how to keep it; where they
disagree, this file wins: fix the skill in the change that finds it.

**The agents those skills dispatch are three roles** — `coder` (on Opus, or
Sonnet for a `sonnet` issue), `reviewer` and `merge-fixer` (`.claude/agents/`). Each holds its
role's standing rules, so a brief carries only what one branch adds.
`.claude/settings.json` wires the two hooks in `.claude/hooks/`: one formats the
file an edit just touched, the other readies a cloud container.

### Pull Requests

A PR need not address an issue; when it closes one, its description says
`Closes #N` — check the number, because a wrong one closes the wrong issue
silently. **A fix carries a test that fails without it.**

**Nobody reads the code line by line.** With good infrastructure around it, and a
problem that isn't too complex, the code comes out good. A person's review then
buys little either way: a trivial change gets a glance that adds nothing, and a
change complex enough to need a real read is too complex to review in reasonable
time. So the guardrails — the gates, CI, the house lints and the independent
review — are what keep the code in line. Don't expect anyone to review a PR, and
never leave one waiting for that. If a change only feels safe once a person has
read it, a guardrail is missing: that is an `infrastructure` issue, not a reason
to ask for a review.

- **Every PR is assigned to someone.** If the user asked you to open it, assign
  them; if it closes an issue, assign them there too. If that issue is already
  assigned to someone else, say so and let the user decide — you may keep
  writing the PR meanwhile.
- **When to merge depends on how the work started.**
  - **In a batch** (`issue-batch`), starting the batch is the approval: hand
    each PR to the merge queue once it is ready and, when triggered, its
    independent review is answered.
  - **In a conversation**, the conversation is usually about one theme, and its
    PR is where that theme lands. Keep the PR open while the user is still adding
    to it; when they seem done, offer the merge, and merge on their word.
  - **A PR that only updates dependencies** (Dependabot's, or a package,
    library or tool version) is approved to merge once CI is green, no asking.
  - Either way, once merging is approved carry it through without pausing: label
    the PR `queue`, and the merge queue (`make queue`, `ci-merge`) merges it as
    soon as CI is green. If it hands the PR back, fix forward or report. A PR
    the user said to leave alone waits for them.
- **"Do" / "resolve" / "work" an issue** means the full chain by default, no
  asking between steps: assign the user, create the worktree, implement, run the
  gates, push, and open a ready-for-review PR assigned to them, closing it.
- **If you can't finish** (environment failure, gates that won't pass, a spec
  gap), don't go silent: push what you have, open the PR as a **draft**, comment
  the bottleneck, and tag the user.
- **A PR the gates cannot fully judge gets an independent review before it
  merges** — database access, the API contract, auth, a refactor, CI and the
  gates. The `independent-review` skill keeps the reviewer unbiased; run it on
  request for any PR, batch or not.
- **Decisions are written down, never waited on.** A call the issue left open is
  yours unless *Take the initiative* keeps it for the user (then the PR is a
  draft that names it, and unattended it goes in the box): follow what points
  the way (a rule here, the worked `items` example first, a run of past
  decisions) and record it, with its reason, in the PR. A check only a human
  can do (the page in a real browser, how it looks) never keeps a PR a draft:
  its checklist goes in the PR for later, and a failure found then is a bug.

## Working agreement

These govern how the agent works here. **The user can override any of them, in
the current or a previous prompt**: an explicit instruction wins.

- **Committing and pushing are your call; merging is not.** Commit and push
  whenever you judge a meaningful part of the job done, with the gates for what
  you touched green — on your own branch, never on `main`, and never force-push
  a branch someone else is working on. When to merge is *Pull Requests*' rule.
- **Foundations come first.** The infrastructure, architecture, and gold-standard
  conventions/patterns must already be in place before any feature change is
  made. Don't build on top of a structure that isn't there yet — establish it.
- **Don't multiply Markdown.** Do not create new Markdown files without asking
  the user first. You may edit existing ones, as long as you tell the user what
  you changed.
- **A convention a machine can check is a gate, not a sentence.** Finding what
  can be enforced is Claude's job: a new convention ships with its check, and a
  written one a check could hold gets it on Claude's own say-so. A check has
  tests (a case it must flag, one it must pass), runs in `make check` and CI,
  takes exceptions inline with a written reason, and says in its failure what
  is wrong and what to do. **What a check enforces is not repeated in prose**:
  the check speaks when something is wrong, which is when an agent needs to
  hear it.
- **Memory is the developer's; what the project follows lives in the project.**
  Claude's local memory holds only the developer's preferences and their
  machine's setup; anything the project should follow goes into a `CLAUDE.md`,
  a skill or a doc.

## The no-drift meta-pattern

One `Makefile`, with the `make/` files it includes, defines every gate; **CI
runs those exact targets.** Never add a check that only runs in CI, or only
locally.

```
make check      # everything
make tools      # tools/: ruff + length limits + tests; docs-lint (doc limits, named paths)
make backend    # back-pins (the venv against its pins) + back-lint + back-deadcode + back-build + back-test
make frontend   # front-lint + front-deadcode + front-build + front-test + front-contract
make setup      # once per clone: each commit runs `make pre-commit` (lint only),
                # and merges settle the files `.gitattributes` names
```

**Gates must be green before you push.** Scope your run to the layer you touched
(`make backend` / `make frontend` / `make tools`) and run `make check` before opening a PR.
A red gate is never handed off as "probably pre-existing": re-run that target on
`origin/main`, and only if it is red there too, say so with the output.

**Gates block on correctness; signals inform on quality.** Mutation testing
(backend/CLAUDE.md) is a signal: Claude runs it locally, only on the code that
needs it; it is never a score, and it never holds a merge.

## Starting services

Agents may start `docker compose` services. The test database is the usual one:
`docker compose up -d --wait postgres` whenever a backend gate cannot reach a
database, left running afterwards (it restarts with the machine, and each
worktree keeps its own database inside it). A running app is never the proof:
the gates are. Stop any other service you started when you are done with it.

## Language & i18n

- All code, comments, and docs are **English only**.
- User-facing frontend strings go through `i18next` (`src/i18n/`), never
  hardcoded in components.

## Worktree-per-session workflow

- New work: `git pull` the latest default branch → create a named git worktree
  off it → push a remote branch of the same name. Prefix `feat/` or `fix/`.
- Each worktree has its own test DB, so parallel sessions never collide.
- Name each session after what it's doing.
- Cloud sessions, welcome but not required, keep worktrees off the local disk.

## Upgrade paths (intentionally deferred in the skeleton)

- **Migrations:** `init_db()` uses `create_all` (additive only). Add Alembic
  when schema changes need to be destructive/ordered.
- **Typed SDK:** generate `lib/schemas/` from the backend OpenAPI spec. Until
  then they are written by hand, and `make front-contract` holds them to
  `frontend/openapi.json` (`make openapi` writes it).
