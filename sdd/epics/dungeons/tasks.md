---
epic: dungeons
type: tasks
title: Track long-lived work across parties
status: done
updated: 2026-12-23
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

## T03 — Dungeon tree and web

**Depends on:** T02
**Status:** [x] done

**What:** `guild dungeon show --tree` prints each dungeon as a tree with a glyph per state, and `--open` hides what is done. The web board has a `dungeons` view with the same tree, filters on state and owner, a detail per piece, and token-guarded edits that call the CLI functions. An open quest on the quest board shows its dungeons.

**Acceptance:**
- [x] `show --tree` nests the tasks and PRs of quests and the tasks of epics, and colours only on a terminal.
- [x] `show --open` hides done pieces in the flat and the tree view.
- [x] The web lists dungeons with a progress bar, a collapsible tree and a detail per piece, and escapes free text.
- [x] The web filters by state and owner and keeps the ancestors of matching pieces.
- [x] The web adds, links, unlinks, sets items and clears dungeons with a token-guarded POST; clearing open pieces asks to confirm.

## T04 — Dungeon hints and suggestions

**Depends on:** T03
**Status:** [x] done

**What:** `quest add` and `task add` print the open dungeons that cover or could hold the new piece. `guild dungeon suggest` lists candidate groups: epics spanning parties, cards with several open children and loose quests. `guild next --all` and the web `dungeons` view show the same lines.

**Acceptance:**
- [x] `quest add` and `task add` print a covered-by line or the open dungeons, and print nothing extra without open dungeons.
- [x] `suggest` lists each signal, skips pieces held by an open dungeon and prints `none` when empty.
- [x] `next --all` and the web board show the suggestions of the project.

## T05 — Rebuild web trees only after a new event

**Depends on:** T04
**Status:** [x] done

**What:** The web polls the board every 10 seconds and rebuilt every dungeon tree each time. The trees and suggestions are now kept per database and projects, keyed by the last event and the event count, so a poll with no new event reuses them.

**Acceptance:**
- [x] A poll with no new event reuses the previous trees and suggestions.
- [x] A new event rebuilds them, and other projects get their own entry.

## T06 — Compact dungeon cards and guided linking

**Depends on:** T05
**Status:** [x] done

**What:** The web `dungeons` view showed a wall of text. Each dungeon is now a collapsed summary card with state chips and a no-owner count; rows split kind, ref, title, owner and progress; item state and unlink move into the piece detail; the link form picks a kind and suggests known refs; suggestions and the new-dungeon form sit in closed `<details>`; the sidebar badges dungeons that need attention. `guild dungeon list` shows the no-owner count.

**Acceptance:**
- [x] A collapsed card shows the state chips and the no-owner count and hides the tree; expanding it shows the tree.
- [x] State glyphs carry their state as a title, and a legend names every state.
- [x] The item state select and `Unlink` render only in the piece detail.
- [x] The link form sends `kind:ref` and lists the known refs of the kind.
- [x] Suggestions are closed by default and their button opens the new-dungeon form with the project selected.
- [x] The sidebar counts open dungeons with a blocked or an ownerless piece.
- [x] `guild dungeon list` shows the no-owner count.

## T07 — Show the dungeon and the next loot in the statusline and the party card

**Depends on:** T06
**Status:** [x] done

**What:** The statusline and the web party card showed neither the dungeon a party works for nor the loot it chases. A party or adventurer now shows `▣ <dungeon>` (`▣ —` when no open dungeon holds its work, `+N` for more) and `⟶ <kind>: <text>`, the first promised loot of its quest in progress, cut at 40 characters. The party card shows the same as a `dungeon:` line.

**Acceptance:**
- [x] A linked quest, epic or task shows `▣ <slug>`, `+N` for more dungeons and `▣ —` for none.
- [x] A cleared dungeon, a dropped loot and a discarded loot show nothing.
- [x] The loot comes from the quest with an active task, and is omitted without a promised loot.
- [x] An adventurer resolves its dungeon through its task; an unbound session is unchanged.
- [x] The web party card shows the dungeon and the next loot, or `dungeon: none`.

## T08 — Link new work to a dungeon in one step

**Depends on:** T07
**Status:** [x] done

**What:** Linking new work to a dungeon took a second command, and an adventurer's task stayed outside it. `guild quest add` (`--open` included) and `guild adventurer start` take `--dungeon <slug>`: the dungeon is checked first, then the quest or the task is linked in the same step. The web `Create open quest` form has a dungeon select.

**Acceptance:**
- [x] `quest add --dungeon` links the new quest, an epic quest included.
- [x] `quest add --open --dungeon` links it with no session.
- [x] `adventurer start --task --dungeon` links the task, and the statusline then shows `▣ <slug>`.
- [x] An unknown, cleared or other-project dungeon creates no quest and no adventurer.
- [x] `adventurer start --dungeon` without `--task` is refused.
- [x] `adventurer start` prints the dungeon hint.
- [x] The web form links the new open quest to the chosen dungeon.
