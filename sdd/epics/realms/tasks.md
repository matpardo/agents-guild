---
epic: realms
type: tasks
title: Realms connect guilds on one network
status: done
updated: 2026-10-24
---

# Tasks: Realms connect guilds on one network

## T01 — Realms epic

**Depends on:** —
**Status:** [x] done

**What:** spec, discovery and tasks for realms; `federation` points at it for the realm.

## T02 — Realm hub

**Depends on:** T01
**Status:** [x] done

**What:** `guild realm init|serve|member`: HTTPS file store with pinned certificate, per-guild tokens, routes and limits.

## T03 — Realm client and status

**Depends on:** T02
**Status:** [x] done

**What:** `guild realm join|push|status`: pinned client, counts-only status, local cache, doctor check.

## T04 — Realm panel on the web

**Depends on:** T03
**Status:** [x] done

**What:** the board shows the cached realm status and refreshes it through the same command function.

## T05 — Realm file transport

**Depends on:** T03
**Status:** [x] done

**What:** `guild realm send|inbox|fetch|drop` in the CLI and the web; agents are denied every realm command but `status`.

## T06 — TLS 1.3 only

**Depends on:** T02
**Status:** [x] done

**What:** hub and client require TLS 1.3; a handshake failure is reported apart from an unreachable hub.

## T07 — Guild and realm names

**Depends on:** T03
**Status:** [x] done

**What:** a guild names itself in `guild.json`, a hub names its realm at `init`; `join` checks the token belongs to this guild and `member add` prints the join line.

## T08 — Realm doctor

**Depends on:** T07
**Status:** [x] done

**What:** `guild realm doctor` checks the link from a guild to its hub and the hub itself, in the CLI and the web.

## T09 — Duplicate task ids fail the sync clearly

**Depends on:** T08
**Status:** [x] done

**What:** A `tasks.md` with a repeated task id fails its epic with `duplicate task ids: <tids>` and the other epics still sync; the SDD docs test refuses duplicate ids. The repeated T08 entry is removed.

**Acceptance:**
- [x] Sync reports the duplicate ids for that epic, without a traceback, and syncs the rest.
- [x] `tests/test_sdd_docs.py` fails on a repeated task id.

## T10 — Realm status lists each guild's active parties

**Depends on:** T09
**Status:** [x] done

**What:** The pushed status carries, per active party, its project, dungeons, next loot, state and idle time, ready-to-resume flag and next step, capped and checked on every hop. `guild realm status` and the web Realm panel list them per guild, marking text that looks like an instruction. Statuses without parties stay valid. Decision of the dev 2026-12-23: share both texts for every project.

**Acceptance:**
- [x] A status with and without parties validates.
- [x] A malformed or over-cap party drops the entry.
- [x] The CLI and the web show the parties.
