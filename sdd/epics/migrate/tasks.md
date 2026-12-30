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
