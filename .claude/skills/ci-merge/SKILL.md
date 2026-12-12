---
name: ci-merge
description: Take a finished branch through to merged — what a ready pull request claims, what to run before marking one ready, CI, the merge itself, a red pull request, rebasing. Use when a branch is ready, when a pull request has gone red, or when merging anything into `main`, batch or not.
---

# Getting a branch merged

`CLAUDE.md` states the rules — *Pull Requests* says when a pull request merges,
*The no-drift meta-pattern* says the gates are green before a push. This is how
to keep them. `issue-batch` adds what changes when several branches are in
flight at once.

## What a ready pull request claims

**A ready pull request claims the branch is finished; a draft makes no claim.**

- **Open it as a draft on the first push.** Draft is not decoration on
  unfinished work; it is how work survives a session that ends badly. The
  durable context is the issue, written to be read cold — never rely on a
  hand-back comment existing.
- **Ready means finished.** Never ready a pull request just to get a CI run: in a
  batch it merges the moment CI is green, so a temporary test loop readied for
  a run merges with the loop still in it. The no-drift rule is what makes this
  cheap here — the local gates *are* the CI targets, so the proof on a draft is
  `make check`, run locally. Finished is the coder's claim; CI checks it, and
  a triggered pull request's review comes once CI is green (*The merge, one
  branch at a time*), with the queue holding it until the review's record.
- **A check only a person can run goes under `## For a human`**, as unticked
  `- [ ]` items. Finished does not wait for it (`CLAUDE.md`, *Pull Requests*),
  so the description is where it waits instead, and that one heading is how
  `make checks` finds it once the pull request has merged.

## Before marking it ready

**Green locally.** `make backend` or `make frontend` for the layer you touched
while working, `make check` before marking it ready. CI runs these exact
targets, so a local green is a real prediction — as long as your environment
matches CI's (*CI as it runs today*, below). A `.venv` or a `node_modules` that
has drifted from its manifest is green on nothing; every backend gate refuses a
`.venv` off its pins (`back-pins`), and `node_modules` is still yours to check.

**Not every red is the branch's.**

- Before fixing a red gate in code the branch did not touch, run it on
  `origin/main`. If it fails there too, it is a bug to cite or file, not this
  branch's to fix.
- A failure the machine caused — `No space left on device`, `Cannot allocate
  memory`, a killed process — says nothing about the code: free the space and
  run it again. Never "fix" code that was never wrong.
- A gate this machine cannot run at all (no docker for the test database, say)
  is **named in the pull request**, with the CI job that answers for it — never
  claimed green.

## CI as it runs today

Every CI fact this skill relies on lives in this section, so a change to the
workflows is a change here.

- **One workflow, `ci.yml`, runs on every ready pull request and every push to
  `main`**, and ends in **`CI ok`**, the one check that says CI passed. Its
  first job, `changes`, asks `tools/ci_paths.py` which layers the change
  touches, and the `backend` and `frontend` jobs run only for theirs (that file
  holds the paths). `tools` (`make tools`: ruff and tests for `tools/`, and the
  docs lint) runs on every change. A Markdown-only branch still gets `CI ok`,
  green with the layer jobs skipped.
- **`regression` runs on every pull request**: one closing a `fix` issue (by
  its description, title or a commit message) needs a changed test that fails
  on the base (`make regression PR=N` locally), or an exception line in its
  description. It reads them when it runs and records what it read; an edit
  starts no run, but the queue re-runs the job before a merge when the record
  no longer matches. Re-run it yourself to see the verdict sooner.
- **A draft runs nothing.** Every job is skipped on a draft, so marking a pull
  request ready is the moment anything is checked (`ready_for_review` starts
  the run); until then the local gates are all you have. Push first, then mark
  it ready: a push that lands as the pull request turns ready starts a draft's
  skipped run in the same concurrency group, which can cancel the real one and
  leave the head with no `CI ok`.
- **A red run sends a ready pull request back to draft.** The `draft-on-red`
  job, after `CI ok`, converts it and comments `## CI failed: back to draft`
  with the jobs that failed and the run's link (`gh run view <id>
  --log-failed` reads them). Only for the run of the current head: a run a
  newer push cancelled changes nothing. A fork's pull request gets a
  read-only token, so there the job fails and the pull request stays ready.
- **A merge to `main` takes about a minute to reach other pull requests.**
  GitHub rebuilds each one's merge commit after `main` moves; a run started in
  that minute still tests the old `main`.
- **CI's environment:** `make backend PYTHON=python` on a clean Python 3.14 with
  `requirements.txt` installed fresh, and `bun install --frozen-lockfile`. The
  `tools` job installs only ruff, at the pin in `backend/requirements-dev.txt`.
- **Absent and passing are different states.** A branch that conflicts with
  `main` gets no run at all, and on the pull request page that reads exactly
  like checks that have not started. Wait for `CI ok` on the head commit, and
  never write a wait loop that reads zero completed checks as success:
  `gh pr checks <n>` alongside `gh run list --branch <branch>` tells you
  whether a run exists.
- **Nothing but you stops a red merge** until the repo applies the ruleset that
  requires `CI ok` (README, *Protecting `main`*); a repo made from the template
  starts without it. `gh api repos/{owner}/{repo}/rulesets` says which.

## The merge, one branch at a time

1. `git fetch origin && git rebase origin/main` in the branch's worktree, then
   push with `--force-with-lease`.
2. **Mark it ready**, once `make check` is green. That is what starts CI. A red
   run sends it back to draft with the failures named: fix, push, ready again.
3. **Independent review, when a trigger hits**, once `CI ok` passed on the
   head: invoke the `independent-review` skill. It names the triggers,
   dispatches the unbiased reviewer, who is told what CI ran green, and says
   how the coder answers. The review comes after CI so the reviewer never
   spends its read on code that does not build or pass its tests. A pull
   request that hits no trigger skips this step.
4. **Label it `queue`, once merging is approved.** `CLAUDE.md`, *Pull
   Requests*, says when: in a batch, starting the batch was the approval; in a
   conversation, the user's word; a dependency-only update needs neither.
   Nobody waits to read the code. A pull request the user said to leave alone
   is not labelled.
5. **The queue does the rest** (*Feeding the merge queue*, below): it waits for
   `CI ok` on the head, rebases a conflict, merges as soon as everything is
   green, deletes the branch and frees the worktree, and hands back what needs
   somebody. If CI fails, the hand-back says so: fix forward or report.

Merging by hand is the fallback for a repo where the queue cannot run: wait for
`CI ok` on the head and check that it exists (*CI as it runs today*), merge
with a merge commit pinned to that head over REST
(`gh api -X PUT repos/{owner}/{repo}/pulls/N/merge -f merge_method=merge -f sha=<head>`;
`gh pr merge` goes through GraphQL, which fails when GitHub is having a bad
minute), then remove the worktree and delete the branch
(`deleteBranchOnMerge` is off).

The queue merges a branch that merges cleanly as it is, without a re-run on the
new `main`; what two branches in one layer break together shows as a red
`main` (`issue-batch`, *Merges serialize per layer, not globally*, has why).
**A branch that adds or tightens a gate is the one exception**: the new gate
judges code no run of the branch has seen, so it is rebased onto the `main` it
lands in and re-run before it merges.

## Feeding the merge queue

`make queue` (`tools/merge_queue/`; its package docstring is the design) waits,
rebases and merges so nobody holds a context open through CI. You read diffs
and label; it spends no tokens.

- **Label `queue` once the pull request is reviewed and ready**: marked ready,
  and its `Independent review` comment posted when a trigger hits. Label it over
  REST, `gh api repos/{owner}/{repo}/issues/N/labels -f 'labels[]=queue'`
  (`gh pr edit` is GraphQL, which some proxies refuse). The label is
  the go-ahead, not the proof. Before every merge the queue checks it again:
  every check `.github/rulesets/main.json` requires (`CI ok`) passed on
  the head commit, the review record names that head (`independent-review`,
  *Answering the findings*), what the description closes may be closed, the
  `regression` verdict on the head was reached for what it closes now (else
  the job is re-run and waited on), it does not conflict with `main`, and
  `main` is not red.
- **One watch per clone, in the background**:
  `make queue ARGS=--watch > <scratchpad>/queue.log 2>&1`, and follow the log
  for `HANDED BACK|stopped:|resume:` rather than the watch itself. A watch ends
  after `--for` minutes (70 by default); its last line is the command that
  resumes it, and the line before says the exit status in words. A second
  queue on the same clone exits at once (a lock). `make queue PRS="12 14"`
  takes named pull requests, label or not, until each merged or was handed back.
- **Ask without acting**: `make mergeable PR=N` asks every question the queue
  asks before it merges, read-only (a coder can ask it before readying);
  `ARGS="--watch --dry-run"` runs one read-only pass. Never merge by hand beside
  a running queue: a pull request that must go now is labelled.

**Reading its hand-backs.** Each is one line, `queue: HANDED BACK #N: <reason>`,
with the detail indented under it, and the reason is the first thing to fix. A
hand-back is not a removal: the queue keeps asking, and a pull request whose
answer turns into a pass (a push, an edited description, a review record)
merges on its own.

- **A red `CI ok`, or a conflict its rebase stopped on** (the paths are named):
  back to the coder, or to the `merge-fixer` agent when the fix is mechanical
  (*Rebasing*; `issue-batch`, *Briefing a subagent*, takes the label off
  first). CI drafted it back, and a draft's push runs nothing: whoever
  pushes the fix marks it ready again (the session, after a `merge-fixer`'s
  push), and the queue takes the new head.
- **No `CI ok` on the head**, or a skipped one: absent is not green. Mark it
  draft and ready again, or push, to get a run.
- **The review lane**: no `Independent review` record, or one naming another
  head. Run `independent-review` on what was pushed since, then post a record
  naming the new head. A rebase that resolved nothing needs nothing: the queue
  replays the reviewed change onto the new base, and an identical tree counts.
- **What it closes**, in the description, the title or a commit message (the
  merge commit keeps them, and `fixes #N` there closes #N too): an issue labelled
  `planning` or `human`, a number that is a pull request or a closed issue, or
  a branch `N-…` whose description does not name #N. A keyword counts wherever
  it stands, a quoted example included, so an example is written `#N`, never a
  real number. A description or title is an edit away, a commit message a
  reworded commit; a stage label only the user removes.
- **`` `main` is red: ``** is not a hand-back but a hold: a merge broke `main`
  (two green branches, red together). It is judged per job, since a push run
  skips the layers it did not touch: a later docs-only merge's green `CI ok`
  does not clear a red `backend`. The queue re-runs the failed jobs once, then
  holds every green pull request unless its branch contains the commit that
  broke the job and its own run ran that job and passed it. Fixing it outranks the batch: a `fix` branch cut from the
  current `main`, labelled `queue`, and the line moves once it merges.

The exit status is the most urgent thing to read: 0 nothing to read, 1
something was handed back, 3 GitHub, the network or the machine failed (run it
again, once what its `stopped:` line names is fixed: when `main` changed the
queue's own code, bring the checkout up to `origin/main` first), 4 another queue holds this clone's lock, 5 the credentials were refused.

## A red pull request goes back to draft

CI does it (*CI as it runs today*), so a ready pull request always means one
whose head CI has not found wrong. Read the comment, fix forward in the next
commit, push, and mark it ready again: a draft's push runs nothing. Beyond
that, draft is for work that is genuinely unfinished, blocked, or handed over.

## Rebasing

**Expect conflicts where every feature appends** (`issue-batch`, *The files
where everything collides*, lists them). Two authors both being right is the
common case, and the resolution is usually to keep both sides, ordered
deliberately rather than by merge accident.

- **Mechanical resolutions** — an import list, a locale key, a
  `requirements.txt` line — are fine to do directly. In a batch they are the
  `merge-fixer` agent's (`.claude/agents/merge-fixer.md`), so the branch's
  coder is not resumed for them.
- **Hand one back** when resolving it needs to know *why* the code is shaped as
  it is: a router whose auth dependency matters, two prose paragraphs that need
  ordering, a token whose name is a decision.
