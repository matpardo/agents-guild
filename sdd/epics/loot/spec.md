---
epic: loot
type: spec
title: Declare what quests and dungeons deliver
status: active
owner: matpardo
created: 2026-12-06
updated: 2026-12-06
---

# Spec: Declare what quests and dungeons deliver

## Goal

Loot is a typed outcome statement attached to a quest or a dungeon, so a human reads what finishing the work gives back, not only how far it has come.

## Problem

A quest or a dungeon shows its pieces and their state, but nothing states the outcome the work is for. The reason a piece exists lives in the head of the session that added it.

## Scope

- A loot has a kind: `unlocks` (now N possible), `removes` (Y no longer happens) or `delivers` (artifact Z).
- A loot is `promised` until it is `dropped`; a discarded loot is hidden from lists.
- Quest loot state is derived when read: a done quest drops its loot. Nothing stores or updates it.
- Dungeon loot state is stored and set by hand.
- `guild loot add|set|discard|list` and a repeatable `--loot` on `guild quest add`.

## Out of scope

- Dungeon roll-up of its quests' loot and the quest surfaces (brief, quest board, next).
- The web board.

## Success criteria

- A loot added to a quest shows `promised` and shows `dropped` once the quest is done.
- A dungeon loot changes state only by hand.
- `guild rebuild` replays the loot events into the same table.

## Security and data

- Loot text is capped at 300 characters and goes through the email, secret and project-pattern checks.
- Every loot event is local: it is never exported and never appears in PRs, commits or cards.
