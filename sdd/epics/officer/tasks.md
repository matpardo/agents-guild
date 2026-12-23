---
epic: officer
type: tasks
title: A ranked view of what to do next on this computer
status: active
updated: 2026-12-23
---

# Tasks: A ranked view of what to do next on this computer

## T01 — Officer view in the CLI and the web

**Depends on:** —
**Status:** [x] done

**What:** `guild officer` and the web `officer` view rank asks, ready PRs, idle parties and leftover pendings in capped buckets. `keep`, `unkeep`, `resolve` and `reopen` record the human's decisions as local events; the party card and the board show a keep.

**Acceptance:**
- [x] CLI and web read the same model from `guild/officer.py`.
- [x] Each party is in one bucket, by precedence close, drop, finish, revive.
- [x] Keeps and resolved pendings survive `guild rebuild`.
