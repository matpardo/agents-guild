---
epic: skill-integration
type: discovery
title: Guild registers what workflow skills produce
status: draft
updated: 2026-12-08
---

# Discovery: Guild registers what workflow skills produce

## Open questions

1. Should a party leader with one active task get the PR tracked automatically, or only a reminder? Automatic is faster; a wrong task is easy to fix with `guild pr set --task`. — the dev.
2. Does `pr track` run inside the hook or as a detached job? Inside is simpler but `pr track` calls `gh pr view` today; detached keeps the hook fast but the board shows the PR a few seconds later. — measure the hook time first.
3. PRs opened through a GitHub MCP tool instead of `gh`: same detection on the tool's response, or left to the manual rule? — depends on whether any session uses one.
4. A safety net for PRs nobody tracked: `sync --source gh` could list open PRs of the project repos authored by the dev and not tracked, as a board warning. Worth it, or noise from PRs opened by hand on purpose? — the dev.

## Alternatives

| Option | Pros | Cons |
|---|---|---|
| Skills call guild (first draft) | Every field is at hand in the skill | Breaks the 2026-10-05 boundary: generated repos would carry guild |
| A personal wrapper around `gh` | Catches PRs opened by hand too | Shadows a system tool; fragile with PATH and subagents |
| Watch `PostToolUse` (chosen) | No change outside guild; the hook already runs on every tool call | Only sees PRs opened from a Claude Code session |
| Periodic scan of open PRs | Catches everything | Cannot know the task; would only warn |

## Decisions

- 2026-12-08: the skills stay untouched; guild detects from its own hook (boundary ADR of 2026-10-05).
