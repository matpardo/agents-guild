---
epic: migrate
type: tasks
title: Move the work of one computer to another
status: done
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

## T04 — Import a package into a guild in use

**Depends on:** T03
**Status:** [x] done

**What:** `guild migrate import <folder> [--dry-run] [--rename old=new]` rebuilds the active work of a package without replacing or renumbering anything that is there.

**Acceptance:**
- [x] Two parties, their memory and an open quest arrive; `guild revive --list` shows both ready and none running.
- [x] A changed, extra, linked or malformed package is refused; every problem is listed at once and nothing is written.
- [x] `--dry-run` changes nothing; inside a session only `--dry-run` runs.
- [x] A second run writes nothing, a newer package adds only what is new, and an interrupted memory copy completes.
- [x] Branches arrive under `refs/migration/`; local branches, index and files stay as they were.
- [x] Applying needs a terminal and a typed confirmation, and stops if the plan changed; wrapped and redirected forms are denied to a session.
- [x] Imported single-line text is one line and within its limit; cuts are listed.
- [x] Only `default`, `acceptEdits` and `plan` are carried, no folder outside a registered clone is used, and both are shown per party.
- [x] Every party of a registered project gets a folder to start in, or the import stops and names what to clone.
- [x] Memory with personal data or secret patterns is listed for review without its value.
- [x] An id that matches a different local item stops the import, and no reference lands on a local quest that was not imported.
- [x] A party's memory is written once.

## T05 — Restore a package into an empty guild

**Depends on:** T04
**Status:** [x] done

**What:** the same `guild migrate import <folder>`, run in an empty guild, restores the database with its history, handoffs, memory and config; in a guild in use it behaves as in T04.

**Acceptance:**
- [x] The plan says which way was chosen; housekeeping events only still count as empty, and one party, idea, memory or handoff file makes the guild in use.
- [x] Every table keeps its history except the listed fixes for this computer, and `guild rebuild` gives the same projections.
- [x] `guild revive --list` shows valid commands with folders that exist here, and the handoff is injected on resume.
- [x] A missing clone, a corrupt database, a trigger or view, a wrong last event and a newer schema or event are refused with nothing written.
- [x] A failure before the commit leaves the database as it was and removes the created files that did not change; after the commit nothing is overwritten or removed; work recorded meanwhile is never overwritten; a database locked for 30 seconds stops the restore.
- [x] The package's schema is never adopted: rows are copied into a new database, unknown columns and tables with data are refused, and an older schema restores.
- [x] Only `guild.json` without `outputs_dir` and `projects/<name>.json` are restored, and every restored project config is validated and its commands and paths are listed.
- [x] Control characters are removed from every text and event, and `guild rebuild` still gives the same projections.
- [x] A run killed before the database was loaded can be repeated.
- [x] The live database file is not replaced, and a connection opened before sees the restored data.
- [x] An existing config is kept and listed; a second run writes nothing.

## T06 — Move from the web board

**Depends on:** T05
**Status:** [x] done

**What:** the web board `move` view runs export, the import preview and the import through the same commands as the CLI, and the moving guide is rewritten around the two commands.

**Acceptance:**
- [x] Two parties, their memories and an open quest move into a guild in use through the web, and `guild revive --list` shows both ready and none running.
- [x] A full restore through the web shows the parties without restarting the server.
- [x] An export runs outside the request: the board keeps serving, the running state survives a reload, and a second export or import is refused, from the web and the CLI.
- [x] Apply exists only for the previewed folder and renames, needs the typed word, and writes nothing when the plan changed since the preview.
- [x] Missing or wrong token, host, origin or content type, a relative folder and bad field types are refused; errors show no traceback.
- [x] Text from a package is shown as text.

## T07 — Move the files made for the person

**Depends on:** T06
**Status:** [x] done

**What:** the package carries the folder where sessions leave files for the person, so moved work still finds the documents it names.

**Acceptance:**
- [x] Export copies the folder into `outputs/`, credentials left out, links not followed, included in the secret scan, the sums and the space check.
- [x] The import plan says where to copy each part, with the new name of a renamed party; import writes none of it.
- [x] `check-move.sh` blocks when the folder differs from its copy.
