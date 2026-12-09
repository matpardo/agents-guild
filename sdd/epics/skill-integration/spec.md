---
epic: skill-integration
type: spec
title: Guild registers what workflow skills produce
status: draft
owner: matpardo
created: 2026-09-27
updated: 2026-12-08
---

# Spec: Guild registers what workflow skills produce

## Goal

A PR or an SDD change that a session makes reaches guild without the agent remembering a command, and the repos the skills live in keep no trace of guild.

## Problem

Agents track PRs only because a rule tells them to. Every PR needs a manual `guild pr track` with its task, and the step fails or is forgotten: on 2026-12-07 a party PR was refused because its quest had no task yet. Task keys written by the epic sync skill reach guild only at the next periodic `sync --source sdd`.

The first draft of this spec had the skills call guild. The factory decided on 2026-10-05 that generated repo templates never mention guild (`agents-factory`, ADR `20261005_kera-guild-boundary`), so the skills cannot be the ones to call it. Guild has to notice on its own.

## Approach

Guild already runs a `PostToolUse` hook after every tool call, and the hook input carries the tool name, its input and its response. Guild watches it:

1. **PR opened.** A Bash call that runs `gh pr create` and whose output contains `https://github.com/<owner>/<repo>/pull/<n>`, for a repo of the session's project, is a new PR. If it is not tracked yet:
   - an adventurer tracks it on its own task (a health-job adventurer with no task, as today);
   - a party leader with exactly one active task tracks it on that task;
   - anything else (no active task, several, unbound session) gets one reminder line with the ready-to-run `guild pr track` command, task left for the agent to fill in.
   `--what` comes from the `--title` argument, `--waits` from whether the PR is a draft (`review` for a draft, `CI` otherwise). Flags guild cannot infer (`--needs-human-pr-review`, `--fixes-main`) stay manual; the line that confirms the tracking names them.
2. **SDD edited.** An `Edit` or `Write` on a file under a project's `sdd.root` marks the `sync-sdd` background job due now, so the next prompt sees new tasks and tracker keys.

## Scope

- Detection in `guild hook post-tool-use`, for Bash `gh pr create` and the SDD edit case.
- Automatic `pr track` for the unambiguous cases above, recorded as a normal `pr.tracked` event with a `source: hook` field so the board and history can tell it apart.
- One reminder line for the ambiguous case, through the existing post-tool-use output.
- `GUILD.md` and `docs/hooks.md` describe the automatic tracking; the "Track every PR you open" rule keeps the manual path for PRs opened any other way.

## Out of scope

- Any change to the skills or the factory templates.
- PRs opened by a human, in the browser or by tools other than `gh pr create` (see discovery).
- Inferring review or urgency flags from the PR body.

## Success criteria

- [ ] An adventurer that opens a PR with `gh pr create` sees it on `guild board` under its task with no other command.
- [ ] A party leader with one active task gets the same; with zero or several it gets one reminder line carrying the exact command.
- [ ] Editing a `tasks.md` under a project's SDD root shows the change in `guild next` without waiting for the periodic sync.
- [ ] `grep -ri guild` over the factory templates still finds nothing.

## Security and data

- The hook reads the command line and the tool output that Claude Code already hands it; it keeps only the PR URL and the `--title` value, sanitized and capped like any `--what`.
- A URL whose repo is not in the session's project config is ignored, so output text cannot make guild track a foreign PR.
- The hook must stay fast: work that needs the network (`gh pr view`) runs detached, never inside the hook.
