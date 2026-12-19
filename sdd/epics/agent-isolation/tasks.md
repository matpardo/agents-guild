---
epic: agent-isolation
type: tasks
title: OS-level isolation for agent sessions
status: done
updated: 2026-12-19
---

# Tasks: OS-level isolation for agent sessions

## T01 — Probe the known bypasses under the Bash sandbox

**Depends on:** —
**Status:** [x] done

**What:** a script that tries a direct database write, a config write, `env -u CLAUDE_CODE_SESSION_ID guild ...` and a forged session id, with the Claude Code sandbox on and off, and reports which ones still work. Shipped as `python3 -m guild.isolation_probe`; the sandbox column of the report is a `bwrap` emulation of the sandbox write rule, because the real sandbox also needs `socat` on Linux.

**Acceptance:**
- [x] The report lists each bypass with its result in both modes.

## T02 — Decide and document the isolation setup

**Depends on:** T01
**Status:** [x] done

**What:** pick the sandbox setup (or the separate-user design if the sandbox leaves a high-severity bypass open), record the decision, and update the README trust model and the install docs. Shipped with the check it needs: guild refuses a command without a session id under a Claude Code process. The decision is `sdd/decisions/20261210_sandbox-plus-ancestor-check.md`.

**Acceptance:**
- [x] A decision record exists and the README trust model matches it.

## T03 — Run the suite under the sandbox and document when the sandbox is worth it

**Depends on:** T02
**Status:** [x] done

**What:** the test cleanups run before the test environment is restored (one of them stopped the developer's real `guild web`), tag signing is off in test repos, and `docs/install.md` says what the sandbox breaks in everyday work and when to turn it on (decisión del dev, 2026-12-19: it stays off for this project).

**Acceptance:**
- [x] The full suite passes inside the sandbox.
- [x] The docs say what the sandbox costs and when it pays off.

## T04 — Trim the sandbox setup docs

**Depends on:** T03
**Status:** [x] done

**What:** `docs/install.md` keeps a short note on why the sandbox is not recommended and when to consider it, instead of the full recipe and tables; the README, the other docs and `GUILD.md` match it, and the decision record carries the amendment (decisión del dev, 2026-12-19).

**Acceptance:**
- [x] No doc recommends the sandbox for everyday work.
- [x] The docs still say that the hooks are guardrails, not a boundary.
