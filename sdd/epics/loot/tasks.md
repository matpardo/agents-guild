---
epic: loot
type: tasks
title: Declare what quests and dungeons deliver
status: active
updated: 2026-12-06
---

# Tasks: Declare what quests and dungeons deliver

## T01 — Loot core and CLI

**Depends on:** —
**Status:** [x] done

**What:** a `loot` table, the `loot.added`, `loot.set` and `loot.discarded` events, a core module that lists loot with the derived quest state, `guild loot add|set|discard|list` and `--loot` on `guild quest add`.

**Acceptance:**
- [x] `add` refuses an unknown owner, a bad kind, an empty text, a cleared dungeon and a done quest.
- [x] A quest loot shows dropped once its quest is done; `set` works on dungeon loot only.
- [x] `discard` hides a loot and `rebuild` replays the events into the same table.

## T02 — Dungeon roll-up and quest surfaces

**Depends on:** T01
**Status:** [ ] pending

**What:** a dungeon rolls up the loot of its linked quests; the brief, the quest board and `guild next --all` show the loot of a quest.

## T03 — Web board

**Depends on:** T02
**Status:** [ ] pending

**What:** the web board lists loot and adds, sets and discards it with token-guarded POSTs that call the CLI functions.
