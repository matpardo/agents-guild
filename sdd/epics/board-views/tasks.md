---
epic: board-views
type: tasks
title: Sidebar and views on the web board
status: done
updated: 2026-11-30
---

# Tasks: Sidebar and views on the web board

## T01 — Sidebar and views

**Depends on:** —
**Status:** [x] done — #209

**What:** `guild/web/index.html`, `app.js`, `app.css`: a sidebar grouped by raid plus a solo group, and a pane of sections shown per view (`#needs-you`, `#party/<name>`, `#raid/<name>`, `#adventurers`, `#ideas`, `#quests`, `#overview`) kept in the URL hash; the party and raid selects are removed; the party view shows the merge queue of its raids, or its own; full width, stacked under 480px.

## T02 — Party state in the sidebar

**Depends on:** T01
**Status:** [x] done — #210

**What:** `guild/web/app.js`, `app.css`: each sidebar party row shows its state badge, an open-ask count, the work left and `stopped without report`; parties sort by attention inside each group; a raid header shows its worst member state; `.status-queued` gets a blue colour.

## T03 — Colour resource values

**Depends on:** T01
**Status:** [x] done — #211

**What:** `guild/web/app.js`, `app.css`, `index.html`: resource values on the web board are coloured pills (disk percent, RAM available, deltas, `new`, flags, unmeasured states) from named thresholds; the header machine summary is one wrapped line of pills; the sidebar shows a compact disk pill.

## T04 — Live needs-you counts

**Depends on:** T01
**Status:** [x] done

**What:** `guild/web/app.js`, `app.css`: the board refreshes every 10 seconds instead of 15; each sidebar needs-you count above zero (asks, ready, blocked, context high) is a pill coloured by its type, a zero stays muted.

## T05 — Tasks per day

**Depends on:** T01
**Status:** [x] done

**What:** `guild/commands/board.py`, `guild/web/app.js`, `app.css`, `index.html`: each party model carries `daily_tasks`, the tasks created and done per local day over the last 15 days; the party and raid views show them as a table under the merge queue (a raid sums its members), and `guild board --party|--raid` prints the same rows.

## T06 — Rest days in tasks per day

**Depends on:** T05
**Status:** [x] done

**What:** `guild/commands/board.py`, `guild/web/app.js`: each `daily_tasks` day carries `active`, true when a session of the party recorded an event that day; the CLI rows and the web table show `-` for an inactive day with no task created or done, so a day the party was off reads apart from a day a session produced nothing.

## T07 — Explain the dash in tasks per day

**Depends on:** T06
**Status:** [x] done

**What:** `guild/commands/board.py`, `guild/web/app.js`: each `-` cell of the web table carries a tooltip and the CLI rows end with a dim legend line, both saying a `-` means no session event that day and that a session idle across midnight also shows `-`.

## T08 — Task progress on party and raid views

**Depends on:** T07
**Status:** [x] done

**What:** `guild/party_progress.py`, `guild/commands/board.py`, `guild/web/app.js`, `app.css`, `index.html`: each party model carries `blocked_groups`, the blocked tasks of its active quests grouped by reason; the party and raid views show the tasks done of the total, a bar per quest, the active, blocked and queued counts and the blocked groups above tasks per day (a raid sums its members), and `guild board --party|--raid` prints the same as `PROGRESS` lines.

## T09 — Mark days before the party existed

**Depends on:** T07
**Status:** [x] done

**What:** `guild/commands/board.py`, `guild/web/app.js`: each tasks-per-day entry carries `existed`, false for a day before the party's first leader started; such a day shows `x` instead of `-` in the CLI rows (with a legend line) and in the web table (with a tooltip), and a raid day exists when any member existed.

## T10 — Guild-wide tasks per day and activity chart

**Depends on:** T09
**Status:** [x] done

**What:** `guild/commands/board.py`, `guild/web/app.js`, `app.css`, `index.html`: the board model carries `guild_activity`, the tasks created and done per local day over the last 15 days across every quest (closed parties and quests with no party, counted as `adventurers`, included) and the done counts per contributor; the `needs you` view shows the same table, a new `activity` view adds a stacked bar chart of tasks done per day by contributor, and the unfiltered `guild board` prints `GUILD TASKS PER DAY` with a done row per contributor.

## T11 — No-party contributor label cannot clash with a party

**Depends on:** T10
**Status:** [x] done

**What:** `guild/commands/board.py`: the tasks of quests with no party count under the contributor `(adventurers)`, a label the party name rule never allows, so a party named `adventurers` keeps its own row and chart segment.

## T12 — Triage view for stale work

**Depends on:** T11
**Status:** [x] done

**What:** `guild triage [--days N]` and a web `triage` view list what has been idle for N days (default 14): parties no session runs, open quests untouched, ideas linked to nobody, done adventurers not dismissed and open asks. Each row shows the existing command or web action for it: revive, assign, delete, dismiss.

**Acceptance:** (all [x]) CLI and web read the same model from `guild/triage.py`; rows with an unknown date are never listed; a party close and a quest drop have no web action, their rows show the command or nothing.
