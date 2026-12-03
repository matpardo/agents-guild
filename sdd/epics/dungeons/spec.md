---
epic: dungeons
type: spec
title: Track long-lived work across parties
status: active
owner: matpardo
created: 2026-12-03
updated: 2026-12-03
---

# Spec: Track long-lived work across parties

## Goal

A dungeon is a long-lived tracker that links the pieces of one large effort, so a human sees its progress in one place.

## Problem

A large effort spans several quests, epics, tasks, PRs and cards, often across parties and over weeks. Today no view ties them together, and ordering quests inside one party has no support either.

## Scope

- Quest order: a party orders its active quests with `after`, and `guild next` follows the order.
- Dungeon model and CLI: a dungeon links pieces of kind quest, epic, task, pr, card or item.
- An item is a free note with a manual state: todo, doing, waiting or done.
- Cards take their state from the synced cards table.
- Dungeon tree and web: the board shows each dungeon as a tree with the state of every piece.

## Out of scope

- Assigning work: a dungeon never starts, takes or moves work.
- Writing SDD files or tracker cards.

## Success criteria

- [x] A party can order its quests and `guild next` follows the order.
- [ ] A dungeon links pieces of every kind from the CLI.
- [ ] The web board shows the dungeon tree.

## Security and data

A dungeon only aggregates data already in the ledger and adds item text typed by the human. Item text follows the same local-only rules as other free text. Quest order is validated: unknown, foreign, finished and cyclic references are refused.
