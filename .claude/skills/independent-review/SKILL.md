---
name: independent-review
description: Get an unbiased review of a pull request before it merges — a fresh, read-only reviewer that never saw the coder's reasoning, then the findings answered on the PR. Use before merging a PR that touches database access, the API contract, auth, CI or the gates, or is a refactor; and whenever the user asks for a PR (open or already merged) to be reviewed. Batch or not.
---

# Independent review

## Why it exists

Nobody reads the code line by line (`CLAUDE.md`, *Pull Requests*), so besides the
gates a PR gets exactly one read: this one. A coder reviewing its own diff reviews
what it *meant* to write, not what it wrote. The gates catch what a machine can
state; they cannot tell you that a query leaks another user's rows or that the
frontend schema no longer matches the backend's. So a PR that touches what the
gates cannot see gets one more read, by an agent that reads it the way an
outsider would and is never told what to think of it. **Everything below exists to keep the coder's bias out of the reviewer.**

The review itself is Claude Code's built-in `code-review` skill. It ships with
Claude Code and is updated whenever the model changes, so this skill only says
**when** to run it, **how to dispatch it without bias**, and **what to do with
what it finds**. It never restates how to review — that part would go stale here
and stay current there.

## When

Before the merge, once `CI ok` passed on the PR's head (`ci-merge`, *The merge,
one branch at a time*), when the PR hits any **trigger**:

- **Database access** — it adds or changes a query, a repository in
  `backend/repositories/`, or a model in `backend/models/`.
- **The API contract** — it changes a request or response shape: a Pydantic
  schema in `backend/schemas/` or its hand-made mirror in
  `frontend/src/lib/schemas/`. `make front-contract` checks each request's
  answer and JSON body by field name, kind, scalar type and nullability;
  query and path parameters, an enum's members and an endpoint no request
  calls have only this review.
- **Auth** — the password and token code in `backend/utils/security.py`, the
  current-user dependency in `backend/api/deps.py`, the login handler in
  `backend/api/v1/auth.py`, the throttle in front of it in
  `backend/core/rate_limiter.py`, which side of `get_current_user` a router
  sits on in `backend/api/endpoints.py`, or how
  `frontend/src/lib/api/client.ts` carries the token.
- **A refactor**, on either side: code moved across files or layers with the
  intent of unchanged behaviour, or any PR adding more than ~1000 lines.
- **CI and the gates** — `.github/workflows/`, the `Makefile` and `make/`,
  `backend/tools/`, `frontend/eslint-rules/`, `frontend/scripts/`,
  `frontend/eslint.config.ts`, `frontend/knip.ts`, or the lint and test config the gates run.

The paths each trigger covers are listed once, in `tools/review_triggers.py`:
the merge queue reads it to hold a triggered PR until its review record exists,
and `make tools` fails while a path named above is missing from it. Ask it about
the branch checked out with `python3.14 -m tools.review_triggers`, after a
`git fetch origin main` (another commit: add it, as in `git fetch origin
pull/<n>/head` then `FETCH_HEAD`): it names the triggers hit and the review's
level.

And **on demand**: whenever the user asks for a PR to be reviewed, open or
already merged (*Catching up on a merged PR*, below).

## Dispatch

- **The `reviewer` agent**: the `Agent` tool with `subagent_type: "reviewer"`
  (`.claude/agents/reviewer.md`). **Never `"fork"`** — a fork inherits the
  coder's whole context, and with it the bias this skill exists to avoid. Its
  definition holds what every review shares, so the prompt does not repeat it:
  it has no tool that edits or writes a file, it works in a detached worktree
  of its own, it probes in the scratchpad, and it writes nothing to GitHub. It
  still has a shell, so the last two are its instructions, not a lock.
- **Its description names the PR** (`Independent review of PR #<n>`), so
  `make claude-usage` can tie the review's tokens to it.
- **Its level is the trigger tool's** (`level:` in its answer), and `high`
  when it names none (no trigger hit, or a merged PR, which it cannot judge):
  pass it as the `Agent` tool's `effort` and as the `code-review` level in the
  prompt. The
  model stays Opus (the agent's definition): this read is the only one the
  code gets.
- **The prompt carries only what an outsider would get:** the PR number, the
  issue it closes, what CI ran green on the head, the steering for the PR's
  nature, and the template below. CI's verdict is a machine's, read from
  `gh pr checks <n>`, never the coder's word, so it carries no bias; it spares
  the reviewer re-running what CI already ran.
  **Not** a summary of the change, the coder's rationale, what was already
  checked, which differences are "known and fine", or what you expect it to
  find. The PR description is fair game — it is what the author tells every
  reader — and the reviewer tests its claims rather than trusting them.
- **A later round reviews only the changes since the last one read** (the
  template's last paragraph), not the whole PR again. When that head is no
  longer an ancestor of the current one (`git merge-base --is-ancestor`; the
  branch was rebased between rounds), the round reads the whole PR. The last
  round's findings are no bias: they come from a reviewer, not the coder.
- **One reviewer per PR**, all dispatched in the same message when there are
  several. A stacked PR is reviewed on its own diff (`gh pr diff` compares
  against its base); say so in the prompt, so the reviewer does not report the
  base's code as this PR's.

### Prompt template

```
Review PR #<n> of this repository. <If stacked: "Its base is PR #<m>; review
only this PR's own diff.">
It closes issue #<i> — read it with `gh issue view <i>`; it is what the PR is
meant to deliver. <Or: "It closes no issue; its description says what it is
for.">

CI passed on its head, <full sha> (`CI ok`): <each job that ran, e.g. "tools;
backend: lint, dead code, build, tests">. The code builds and its tests pass, so
do not spend the review re-running them. Judge what CI cannot: whether the tests
have substance, and whether the decisions here satisfy the issue's intent.
Approve it (`isApproved: true`) when what worked still works, no bug someone
will meet in real use came in, no serious security issue did, and the intent is
delivered. Anything else you would improve goes in the list with its severity
and does not hold the approval; an empty list is fine.

Run the `code-review` skill on the PR at `<level>`, without `--comment` and
without `--fix`.
<A later round, instead: "This is round <k>. The last round read <its full
sha>; its comment on the PR lists what it found and how each finding was
answered. Review only what changed since, `git diff <that sha>..<the head>`:
run the `code-review` skill on the PR at `<level>`, without `--comment` and
without `--fix`, scoped to that range; read the rest of the PR only as context.
Answer two questions: does each finding the last round raised stand answered
as its comment says, and did these commits make a new problem? Older code
counts only when these commits make a defect in it reachable or worse, and
what an earlier round passed, or a reviewer withdrew, is not raised again; a
blocker the coder declined is reported as not fixed unless its reason
holds.">

Look especially for: <the steering list for each trigger the PR hits, pasted
whole>.
```

### Steering, by trigger

Paste every list whose trigger the PR hits.

- **Database access** — the database is touched in `repositories/` and nowhere
  else; repositories `flush()` and the caller commits (the rollback-per-test
  fixture depends on it); reads stay scoped to their owner, so one user never
  sees another's rows; NULLs; the ordering and tie-breaks callers rely on; caps
  and pagination; N+1 queries and lazy loads that fail under async; `create_all`
  is additive, so a column changed or removed in a model is not changed in an
  existing database; tests that would fail before the change and pass after.
- **The API contract** — the Pydantic schema and its `lib/schemas/` mirror agree
  field by field (names, optional versus required, types, enums, defaults);
  status codes and error bodies; every frontend caller of a changed endpoint;
  both halves in this one PR, never split.
- **Auth** — every new router sits on the intended side of `get_current_user`;
  an authenticated user still cannot read or change someone else's data; the
  token lives only in `lib/api/client.ts`; a 401 is handled, not swallowed; no
  secret or hash is logged or returned.
- **Refactor** — behaviour parity (same output for the same input); callers
  left on the old path; layer direction still one way (`api/` → `schemas/` →
  `repositories/` → `models/`); public contracts unchanged; moved code still
  tested; dead code left behind; scope beyond the refactor.
- **CI and the gates** — a red gate still fails the job; triggers still fire
  (draft PRs, `ready_for_review`, the `changes` path list, branches) and
  `CI ok` still `needs:` every job; `make` locally and Actions still run the
  same target (the no-drift rule); a lint rule still catches what it claims, and
  its own tests say so; caching cannot mask a failure; permissions and secrets
  minimal; a test that reads a file outside its own layer has that file in its
  layer's paths in `tools/ci_paths.py`, or a change to the file alone skips the
  test in CI. `tools/layer_reads.py` catches a read through a literal path; one
  built at run time, or a whole directory copied, is still the reviewer's.

## Answering the findings

The coder answers: resumed with `SendMessage` when it is a subagent, or this
session when it wrote the PR. Relay each finding whole — the place, the defect,
the scenario — never a one-line label the coder has to ask about. The relay
adds no scope of its own: before asking for more than the finding, re-read what
the issue leaves behind, since an owner's "port only the core" outranks a
reviewer's idea. The reviewer can be wrong, so every finding is checked against
the code first. Its report opens with **`isApproved`**, which is `false` only when
the PR fails one of the four conditions in `reviewer.md`. The findings follow,
each with a severity (`low`, `medium`, `high`), and those that hold the approval
are marked `blocks:`. Then:

1. **Blockers** are fixed on the PR's branch. Anything declined gets its
   reason. A finding that needs a decision that is genuinely the user's (see
   `CLAUDE.md`, *Take the initiative*) goes to them, and the PR goes back to
   draft, naming it.
2. **Everything else is the coder's call**, whatever its severity: take it,
   file it when it meets *Issues*' bar, or leave it with a line saying why. **An
   approved PR merges as it is by default**, because what is taken after an
   approval is read by a round of its own, on just those commits (step 4): take
   only what is worth that round. On a PR that is not approved a round is coming
   anyway, so the cheap ones are taken along with the blockers. Once a round
   has read improvements taken after an approval, the improvements it lists are
   left, with a line saying so: only its blockers are answered, so the rounds end.
3. The gates are re-run (`make backend`, `make frontend` or `make check`), the
   branch pushed, and `CI ok` waited for on the new head. In a stack, the PRs
   above are rebased onto the fix.
4. **Not approved, or approved with improvements taken: one PR
   comment headed `Review round <k>`** (`: not approved` or `: improvements
   taken` after it), whose next line is `Read head: <the full sha the reviewer
   read>`, listing each finding and what became of it. Then the next round
   reviews the changes since that head (*Dispatch*). It is not a record: the
   queue counts none until a round approves the head it read.
5. **Approved, with nothing pushed after the head it read: one PR comment,
   headed `Independent review`**, lists every round's findings and what became
   of each: fixed (with the commit), taken, left or declined (with why), or
   sent to the user. Say so if there were no findings, too. Since no person
   reads the code, this comment is the record that the review happened. The
   heading is the comment's first line, alone or with a short note in
   parentheses (`## Independent review (second round)`), and the next line
   names, in full, the head that round read, which is still the branch's:
   `Reviewed head: <sha>`. The record vouches only for code a reviewer read.
   The merge queue counts it for that head only, or for a rebase of it that
   resolved nothing (its tree is exactly the reviewed change replayed onto the
   new base); anything else pushed after it owes a review of the new commits
   and a new record naming the new head. Post it from the PR's author or an
   assignee: nobody else's counts.
6. When two rounds have each found a hole in the same mechanism, the third
   replaces the mechanism rather than patching it again.

Then the PR carries on along `ci-merge` to merged. The review runs alongside the
gates and CI; it never replaces them.

## Catching up on a merged PR

Same dispatch, on the merged PR's number. Its fixes go in a **new PR** off
`main`, whose description names the reviewed PR; the `Independent review`
comment goes on the reviewed PR and links the fix.

## Common mistakes

- Dispatching a `fork`. That is the coder again, with the coder's blind spots.
- Dispatching before `CI ok` passed on the head. The reviewer is told the code
  builds and its tests pass; that has to be true of the head it reads.
- Giving a later round the whole PR. It re-reads what the last round settled
  and spends its effort there instead of on what changed.
- Briefing the reviewer with the coder's summary "to save it time". It then
  reviews the summary, not the code.
- Letting the reviewer push its own fixes. It reports; the coder fixes.
- Merging a triggered PR before its `Independent review` comment exists.
- Posting the `Independent review` record when `isApproved` is `false`. The
  queue would merge the head before the next round reads the fixes.
- Taking every improvement on an approved PR. Each batch costs a push, a CI run
  and a round; approved means it can merge now.
- Posting the record before the fixes are pushed. It then names a head that is
  no longer the branch's, and the queue hands the PR back.
- Waiting for a person to review the code after this one. Nobody will; this
  review and the gates are what the PR gets.
- Skipping the review because the diff is small. The trigger is what the change
  touches: a ten-line change to a repository's query is reviewed; a 300-line
  locale sweep is not.
