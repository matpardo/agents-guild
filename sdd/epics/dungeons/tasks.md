---
epic: dungeons
type: tasks
title: Track long-lived work across parties
status: active
updated: 2026-12-03
---

# Tasks: Track long-lived work across parties

## T01 — Quest order

**Depends on:** —
**Status:** [x] done

**What:** a party orders its active quests with `guild quest order`; `guild next` skips a quest until the one it runs after is done. The board, the brief and the web show the order.

**Acceptance:**
- [x] `guild quest order <slug> --after <other>` and `--no-after` set and clear the order.
- [x] Unknown, foreign, open, finished, self and cyclic references are refused.
- [x] `guild next` prefers the current quest and skips blocked quests.
- [x] The web sets and clears the order with a token-guarded POST.

## T02 — Dungeon model and CLI

**Depends on:** T01
**Status:** [x] done

**What:** `guild dungeon` adds a dungeon and links quests, epics, tasks, PRs, cards and items to it. A core module derives the tree with the state, owner, open asks and next step of every piece. The brief, the quest board and `guild next --all` show the dungeons of a quest. The CLI is the only surface in this task.

**Acceptance:**
- [x] `add`, `link`, `unlink`, `set-item`, `show`, `list` and `clear` work for sessions, adventurers and the human terminal.
- [x] Every kind of piece links, and an unknown piece, a duplicate and a cleared dungeon are refused.
- [x] The tree derives each state from the ledger; items hold the only manual state.
- [x] `rebuild` replays the dungeon events into the same tables.
- [x] No output that leaves the CLI mentions dungeons.
