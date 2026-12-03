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
