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

## T03 — Move the state projects keep outside guild

**Depends on:** T02
**Status:** [x] done

**What:** the project config key `state_paths` names the files and folders where a project's tools keep state; export copies them into the package and `check-move.sh` compares them with it.

**Acceptance:**
- [x] `state_paths` accepts unique absolute or `~/` paths and refuses globs, `/` and the home folder.
- [x] Each path is copied under `project-state/`, credentials left out and reported, links inside not followed, included in the secret scan and the sums.
- [x] A missing path is a warning; one overlapping the guild data or config folders or the destination stops the export.
- [x] The report lists the paths, and asks about state outside guild when a project with jobs or commands names none.
- [x] `check-move.sh` blocks when a configured path is not in the package or differs from it.
