---
epic: human-ready-prs
type: tasks
title: PRs that are really ready for the person
status: done
updated: 2026-10-24
---

# Tasks: PRs that are really ready for the person

## T01 — Sync reads head freshness facts

**Depends on:** —
**Status:** [x] done — #179

**What:** `sync --source gh` stores per PR the number of comments and reviews by other authors after the head commit, and whether the project's CI label is on the PR.

**Acceptance:**
- [x] `prs.comments_after_head` and `prs.ci_label` are filled by sync and survive `guild rebuild`; a project without `human_ready.ci_label` stores no label flag.

## T02 — Billing-caused PR check failures are classified

**Depends on:** T01
**Status:** [x] done — #180

**What:** A PR whose checks fail while main is blocked by billing is classified as billing, not as a real failure.

**Acceptance:**
- [x] The classification is stored and no output sends such a PR to fix failing checks.

## T03 — human-ready in the queue and ready-check

**Depends on:** T01, T02
**Status:** [x] done — #181

**What:** The merge-queue model computes the human-ready state per PR and `ready-check` prints it with what is missing.

**Acceptance:**
- [x] `ready-check` exits 0 only when the PR can be merged by hand; CLI and web show the same state.

## T04 — Review trace validator

**Depends on:** T03
**Status:** [x] done — #182

**What:** `human_ready.trace_validator` runs a project command that validates the review trace for the head, and makes the project config accept `human_ready.trace_validator`, which is rejected today as an unknown key.

**Acceptance:**
- [x] The validator runs as argv without a shell, with a timeout; `{head_sha}` is hex and `{pr}` an integer; the comments file is temporary 0600 and deleted.

## T05 — Waits and next read the billing mode

**Depends on:** T03
**Status:** [x] done — #183

**What:** Party waits and `next` read the billing mode of main.

**Acceptance:**
- [x] Neither names a billing-failing PR as needing a fix.

## T06 — WIP 1 in next

**Depends on:** T05
**Status:** [x] done — #184

**What:** `next` gives no new task while an own Ready PR is not human-ready.

**Acceptance:**
- [x] Drafts and PRs that only wait for the CI label do not count.

## T07 — guild review-md

**Depends on:** T03
**Status:** [x] done — #185

**What:** `guild review-md` lists the PRs ready for the person as markdown, in queue order.

**Acceptance:**
- [x] Same PRs and order as the queue.

## T08 — Ready for you on the board

**Depends on:** T03
**Status:** [x] done — #186

**What:** The board (CLI and web) gets a "ready for you" section.

**Acceptance:**
- [x] CLI and web list the same PRs in queue order.

## T09 — guild ask wait and guild pr wait

**Depends on:** T03
**Status:** [x] done — #187

**What:** `guild ask wait <id>` blocks until the ask is answered or dismissed, and `guild pr wait <ref>` blocks until the PR gets a review event that matters for human-ready, its checks finish or it closes. Both read guild's own state after a sync, so a session can run them in the background to wake up on the change. Bot comments that review nothing (budget or trial notices) do not wake it up.

**Acceptance:**
- [x] `ask wait` exits 0 on answered or dismissed and non-zero on an unknown id.
- [x] `pr wait` exits on a new comment or review by another author, on checks going from pending to done, and on close or merge; a notice-only bot comment does not end it.
- [x] GUILD.md tells sessions to start them in the background after `guild ask` and after marking a PR Ready.

## T10 — Ready check refreshes the PR and gates on unread comments

**Depends on:** T03
**Status:** [x] done

**What:** `guild pr ready-check` refreshes the one PR from GitHub before it computes the queue, and fails while the PR has review comments nobody has read. `guild pr ack <ref>` (CLI and web) marks them read. A review bot that comments between the last sync and a merge no longer slips through.

**Acceptance:**
- [x] ready-check picks up comments posted after the last sync; on a `gh` failure it prints `note: state as of last sync` and keeps the stored state.
- [x] Unread comments are a gate: ready-check exits 1 and the web detail lists it; `pr ack` clears it.
- [x] The web never calls `gh` and shows the ack button only when comments are unread.

## T11 — Ready for review list in needs you

**Depends on:** T08
**Status:** [x] done

**What:** The board (CLI and web) lists every open Ready tracked PR under "ready for review", right after "ready for you" and without the PRs already there, each with its owner (party, adventurer or solo player), its state and what is missing.

**Acceptance:**
- [x] Drafts, merged and closed PRs and the PRs of "ready for you" are left out; Ready PRs that cannot merge yet are listed with what is missing.
- [x] CLI and web show the same PRs, honor the party and raid filters, and the web sidebar counts them.
