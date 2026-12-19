# ADR: Agent sessions are isolated by the Bash sandbox plus an ancestor check

- **Date:** 2026-12-10
- **Status:** accepted, amended 2026-12-19

## Context

The hooks read command text, so they are guardrails: an agent could write the database or a project config directly, or act as the human by unsetting `CLAUDE_CODE_SESSION_ID`. Measured with the real Claude Code sandbox on Linux (`guild *` excluded, unsandboxed retries off), the direct writes and the forged session id close, but `env -u CLAUDE_CODE_SESSION_ID guild ...` still matches the exclusion, also behind `nohup` or `timeout`, and runs outside the sandbox as the human.

## Decision

Decisión del dev, 2026-12-10:

- The recommended setup for agent sessions is the Claude Code Bash sandbox with only `guild *` excluded. The human turns it on in their own settings; `install.sh` does not.
- Without a session id, guild refuses every command except `statusline` (which names its session) and the hooks (which read it from stdin) when a Claude Code process is among its parents. A parent counts when it is named `claude` or is the pid of a live entry in Claude Code's sessions directory.
- The jobs guild starts in the background fork away from the session before they run, so they keep working without a session id.
- The residual is documented in [docs/install.md](../../docs/install.md#sandbox-agent-sessions) instead of closed.

Rejected: a separate Unix user that owns the database behind a local service. It closes the residual too, but adds a service to install and run.

## Consequences

- Every measured way to pose as the human from a sandboxed command is closed. The excluded forms cannot leave the session's process tree: compound, backgrounded, `setsid`, `tmux` and `systemd-run` forms stay inside the sandbox.
- `guild` must be the only command of a Bash call: in a pipe or a chain it runs sandboxed and fails.
- The check reads `/proc`, so it does nothing on macOS.

Revisit the separate user if the residual matters, or if a Claude Code release changes how `excludedCommands` matches.

## Amendment, 2026-12-19

Decisión del dev: the sandbox is no longer the recommended setup. It breaks `git fetch`, `git push`, signed commits, `gh`, worktrees and `docker`, and excluding those leaves too little protection for the daily cost. It stays an option for sessions that run untrusted code or work unattended. The ancestor check stays.
