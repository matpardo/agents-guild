---
epic: skill-integration
type: tasks
title: Guild registers what workflow skills produce
status: draft
updated: 2026-12-08
---

# Tasks: Guild registers what workflow skills produce

## T01 — Rewrite the spec around the template boundary

**Depends on:** —
**Status:** [x] done

**What:** The first draft had the skills call guild, which the 2026-10-05 boundary forbids. The spec now has guild detect PRs and SDD edits from its own post-tool-use hook; open questions go to discovery.

**Acceptance:**
- [x] `spec.md`, `discovery.md` and `tasks.md` describe hook-side detection and leave the skills untouched.

## T02 — Detect a PR opened with gh and track it for an adventurer

**Depends on:** T01
**Status:** [ ] pending

**What:** `post-tool-use` recognizes a successful `gh pr create` for a repo of the project and tracks the PR on the adventurer's task (a health-job adventurer without one).

**Acceptance:**
- [ ] The PR is tracked with `--what` from `--title`, `--waits` from draft state, and a `source: hook` event field.
- [ ] A URL for a repo outside the project config is ignored.
- [ ] The hook does no network call.

## T03 — Party leaders: track on the single active task, otherwise remind

**Depends on:** T02
**Status:** [ ] pending

**What:** A party leader with exactly one active task gets the same tracking; zero or several active tasks, or an unbound session, get one reminder line with the prefilled command.

**Acceptance:**
- [ ] Both paths are covered by hook tests.

## T04 — An SDD edit makes the sdd sync due

**Depends on:** T01
**Status:** [ ] pending

**What:** An `Edit` or `Write` on a file under a project's `sdd.root` marks `sync-sdd` due now.

**Acceptance:**
- [ ] A test edits a `tasks.md` and sees the job due.

## T05 — Docs and agent rules

**Depends on:** T02, T03, T04
**Status:** [ ] pending

**What:** `GUILD.md`, `docs/hooks.md` and `docs/commands.md` describe the automatic tracking and keep the manual rule for other PRs.
