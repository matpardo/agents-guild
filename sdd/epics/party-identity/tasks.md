---
epic: party-identity
type: tasks
title: A session leads one party for its whole life
status: done
updated: 2026-11-09
---

# Tasks: A session leads one party for its whole life

## T01 — Refuse a second party for a bound session

**Depends on:** —
**Status:** [x] done — #198

**What:** `party start` and `party resume` check the session's current binding first and raise a `GuildError` naming the party it leads. A failing test reproduces the switch before the fix.

**Acceptance:**
- [x] A session that leads party A cannot start or resume party B.
- [x] Resuming party A from its own leader session still succeeds.

## T02 — Deterministic binding and a drift finding

**Depends on:** T01
**Status:** [x] done — #198

**What:** `resolve_binding` picks the most recent `party.started` or `party.resumed` of the session. A drift rule and a `guild doctor` check report a session that leads more than one active party.

**Acceptance:**
- [x] A rebuilt database with a double binding resolves the same party every time and shows one drift finding.

## T03 — Identity docs

**Depends on:** T01
**Status:** [x] done — #198

**What:** `GUILD.md` says a session never switches party; `README.md` documents the refusal and the finding.

**Acceptance:**
- [x] `GUILD.md` names the rule next to the binding rule.

## T04 — A party name is never reused

**Depends on:** T01
**Status:** [x] done

**What:** tests guard that `party start` and `adventurer promote` refuse the name of a closed party, and `README.md` says a name always means one party and its history.

**Acceptance:**
- [x] Starting or promoting onto a closed party's name fails with `already exists`.

## T05 — Party goal and done condition

**Depends on:** T01
**Status:** [x] done

**What:** `party start` and `adventurer promote` require `--goal` and `--done-when`; `guild party set` and the web party card change them; the board, `revive --list`, `brief` and the handoff file show them; `task add` requires `--reason` while the party has a done condition. Decisión del dev, 2026-11-09.

**Acceptance:**
- [x] Starting or promoting without both flags fails; a party started before this replays with no goal and the board says `no goal`.
- [x] `task add` without `--reason` is refused on a party with a done condition.

## T06 — Star parties

**Depends on:** T05
**Status:** [x] done

**What:** `guild party star|unstar` and the web Star button mark the parties the human is working on; the web sidebar lists them in a `★ starred` group above the raids and the board text prints them first with `★`.

**Acceptance:**
- [x] A starred party shows in the starred sidebar group and in its normal group; starring a closed party or twice is refused.

## T07 — Revive starred parties

**Depends on:** T06
**Status:** [x] done

**What:** `guild revive --starred` and the web `Revive starred` button relaunch only the starred parties; adventurers are never starred, so they are left out.

**Acceptance:**
- [x] `--starred` launches only starred parties and answers `no starred party to revive` when none is starred.
- [x] `POST /api/revive/starred` runs the same command; the button shows only when a starred party is revivable and asks for a second click.
