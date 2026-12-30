---
epic: migrate
type: spec
title: Move the work of one computer to another
status: active
owner: matpardo
created: 2026-12-30
updated: 2026-12-30
---

# Spec: Move the work of one computer to another

## Goal

Two commands move the active work of one computer to another without losing or duplicating anything.

## Problem

A move done by hand meant rebuilding the package several times. Parties were recreated as open quests and a queue of work kept outside the database was nearly missed. Stashes and uncommitted files travel as loose copies, or not at all.

## Scope

- Pack each clone completely into one verified bundle: branches, tags, detached worktrees, every stash with its untracked files and a snapshot of each dirty worktree.
- `guild migrate export <folder>` writes the package: active work, database copy, handoffs, memory, config, project state paths and a report of what moved and what did not.
- `guild migrate import <folder>` rebuilds it, into a guild in use (active work only) or into an empty one (full restore).
- Import writes nothing while there are name clashes; it is repeated with `--rename old=new`.
- An agent may run export and `import --dry-run`; only the human applies an import, from the terminal or the web.
- CLI and web.

Tasks after T01 are added by their PRs.

## Out of scope

- Syncing two guilds continuously and merging two databases.
- Copying credentials, Docker volumes, agent transcripts or personal files.
- Submodules, LFS objects and bare repositories.

## Success criteria

- [ ] Two parties, their memories and an open quest move into a guild in use, and `guild revive --list` shows both ready and none running.
- [ ] A restore into an empty guild is tested.
- [ ] Import works from the CLI and the web.
- [ ] `check-move.sh` accepts an exported package and blocks when something is missing from it.

## Security and data

- The package holds source code and local records: it is private, and an encrypted drive is recommended.
- Untracked files that look like credentials are never packed and are listed as left out. Files already in git history, and stashes, are packed as they are.
- Packing reads the source repository and writes nothing in it.
- An imported package is data from another computer: it is checked against its sums, never starts a session, and nothing from it is written into project state paths.
- A full restore trusts the package: its project configs hold commands and prompts. Restore only a package you made yourself, and read the commands the plan lists.
