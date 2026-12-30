---
epic: migrate
type: tasks
title: Move the work of one computer to another
status: active
updated: 2026-12-30
---

# Tasks: Move the work of one computer to another

## T01 — Pack a repository completely

**Depends on:** —
**Status:** [x] done

**What:** a core module packs one clone into one verified bundle, and `check-move.sh` accepts the stashes and dirty worktrees held in it.

**Acceptance:**
- [x] Branches, tags, detached worktree commits, every stash and dirty worktrees are restored from the bundle.
- [x] The source repository is not changed.
- [x] Untracked credential files are left out and reported.
- [x] `check-move.sh` passes for a packed repository and blocks when it changed afterwards.

## T02 — Export the work into a package

**Depends on:** T01
**Status:** [x] done

**What:** `guild migrate export <folder> [--allow-live]` writes the package: state of the active work, a bundle per clone, database copy, handoffs, memory, config without credentials, report and sums.

**Acceptance:**
- [x] `state.json` holds the active work, each item with the id of the event that created it.
- [x] `check-move.sh` accepts an exported package and blocks when something is missing from it.
- [x] A repeated export replaces the package; a failed one leaves the earlier package and no temporary folder.
- [x] Export refuses live sessions unless `--allow-live`, records no event and changes nothing in the guild, config or Claude folders.
- [x] Credentials and symbolic link targets stay out; possible secrets are reported by file and line.
- [x] A clone that cannot be packed gives an incomplete package and exit 1.

