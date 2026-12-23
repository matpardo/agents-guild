---
epic: officer
type: spec
title: A ranked view of what to do next on this computer
status: active
owner: matpardo
created: 2026-12-23
updated: 2026-12-23
---

# Spec: A ranked view of what to do next on this computer

## Goal

Open one view and see, in order, what to do next: the asks and PRs that wait for the human, then the parked work to revive, finish, close or drop, and the pendings left by past closes.

## Problem

A computer keeps ten or more idle parties. The board lists them by age, and the human opens each one to decide whether it is worth reviving. Pendings written at close time are read once and forgotten.

## Scope

- `guild officer [--json]` and a web `officer` view, both read from the board model.
- Six buckets with caps: act now, revive, finish, close, drop, pendings.
- Keeps (a party kept out of the drop list until a date) and resolved pendings, recorded as local events.

## Out of scope

- A skill that loads the context and answers questions about it: it comes in a second change.
- A filter by project.

## Success criteria

- [ ] A human sees the next action without opening a party.
- [ ] A decision to keep a party or to resolve a pending is visible in the CLI and the web, and survives a rebuild.

## Security and data

- Reasons pass the same personal-data check as other reasons. Keeps and resolved pendings are local events; nothing leaves the computer.

## Decisions

- This epic has a different goal than the archived `officers` epic (watchers that call a model): it only ranks and records decisions.
- `keep` requires `--until`, and the leftover pendings include every past close except `none`. Decision of the dev, 2026-12-23.
