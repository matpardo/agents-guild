---
epic: merge-queue
type: tasks
title: Merge queue for raids and parties
status: done
updated: 2026-09-29
---

# Tasks: Merge queue for raids and parties

## T01 — Diff data from gh sync

**Depends on:** —
**Status:** [x] done — #30

**What:** `sync --source gh` fetches changed files, additions, deletions and creation time in one call for open PRs of raid members or parties holding `area:` claims; stores `prs.additions`, `prs.deletions`, `prs.created_at` and `pr_shared_areas`; a fetch failure is a sync failure and keeps the previous rows.

## T02 — Queue ordering

**Depends on:** T01
**Status:** [x] done — #30

**What:** pure `guild/merge_queue.py`: eligible and blocked PRs with exact reasons, topological order over task dependencies, pins and shared-area overlap, a reason per position.

## T03 — Pins

**Depends on:** T02
**Status:** [x] done — #30

**What:** `guild merge-queue pin|unpin`, events `merge_queue.pinned|unpinned`, projection `merge_queue_pins`, authority rules and cycle rejection.

## T04 — CLI

**Depends on:** T02, T03
**Status:** [x] done — #30

**What:** `guild merge-queue [--raid | --party]` with default scope rules and read-only output, and a `next to merge` line on `guild board`.

## T05 — Web

**Depends on:** T02
**Status:** [x] done — #30

**What:** board model `merge_queues` and a read-only merge queue section on the page that respects the raid and party filters.

## T06 — Store review decision, merge state and base branch

**Depends on:** T01
**Status:** [x] done — #94

**What:** `sync --source gh` stores `prs.review_decision`, `prs.merge_state` and `prs.base_branch`; `UNKNOWN` merge state keeps the previous value; old `pr.synced` events replay with the fields empty.

## T07 — Count unresolved review threads

**Depends on:** T06
**Status:** [x] done — #96

**What:** `sync --source gh` stores `prs.unresolved_threads` for open PRs through a `gh api graphql` query; a query failure is a sync failure and keeps the previous count; merged and closed PRs are not queried.

## T08 — Block the queue on review state

**Depends on:** T06, T07
**Status:** [x] done — #97

**What:** the merge queue marks a PR blocked on `changes requested`, `N unresolved threads` and `behind base` next to `merge conflict`; missing data is no signal; `guild next` reuses the same reasons for own PRs.

## T09 — Order stacked PRs after their base

**Depends on:** T06
**Status:** [x] done — #100

**What:** a PR whose `base_branch` is the branch of another open PR of the same repo merges after it; the queue waits on a blocked base and a pin cannot invert the stack.

## T10 — Ready check for one PR

**Depends on:** T09
**Status:** [x] done — #104

**What:** `guild pr ready-check <owner/repo>#<n>` lists every blocker, wait and gate (draft, human review, main red) standing between a PR and its merge, and exits 0 only when the PR is ready to merge.

## T11 — Block a PR on something outside development

**Depends on:** T10
**Status:** [x] done — #111

**What:** `guild pr set --blocked-external "<reason>"` marks a PR that waits on a decision outside development; the queue blocks it and its dependents with `wait: external`, `guild next`, the queue head and `ready-check` skip them, and they do not count against the open-PR caps or `pr_unmergeable`.

## T12 — Human-review PRs can head the queue

**Depends on:** T11
**Status:** [x] done — #157

**What:** a ready PR whose action is `review: human, then merge` is the queue head, so `merge-queue --head`, the board and the next-to-merge lines no longer say `no PR ready to merge` while it waits for the human.

## T13 — A main blocked by billing is external, not red

**Depends on:** T12
**Status:** [x] done — #162

**What:** when every failing check run on main carries the "recent account payments have failed" annotation, sync records main as blocked by billing: the queue, `next`, the board and the web show `MAIN BLOCKED (billing)`, `ready-check` gates on it, and the push hook warns instead of refusing.

**Acceptance:**
- [x] A mixed failure set stays red; old `main.status_synced` events replay as red.

## T14 — Pin before suggesting another merge order

**Depends on:** T03
**Status:** [x] done

**What:** the agent rules and the `merge-queue` docs say the human merges top to bottom and a session never suggests an order other than the queue's: it pins the order it wants first, then gives the queue order.
