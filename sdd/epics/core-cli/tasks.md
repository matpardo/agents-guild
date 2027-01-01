---
epic: core-cli
type: tasks
title: Core CLI for coordinating parallel sessions
status: done
updated: 2026-10-25
---

# Tasks: Core CLI for coordinating parallel sessions

## T01 — Event log, projections and identity

**Depends on:** —
**Status:** [x] done — 76272fd

**What:** SQLite event log with reducers and `rebuild`; session → party binding; writes refused while unbound.

## T02 — Parties, quests, tasks, PRs, asks, notices, claims

**Depends on:** T01
**Status:** [x] done — 76272fd

**What:** the write commands, `sync --source gh`, `seed`, `export`.

## T03 — Hooks

**Depends on:** T02
**Status:** [x] done — 76272fd

**What:** `session-start`, `prompt-submit`, `pre-push`; errors contained to one visible line.

## T04 — Human board and asks views

**Depends on:** T02
**Status:** [x] done — 167005c

**What:** asks first, then notices, then one block per party with PRs nested under their tasks; colors only on a TTY.

## T05 — Agent rules as an importable GUILD.md

**Depends on:** T02
**Status:** [x] done — 3849536

**What:** rules ship with the CLI; `install.sh` links them; imported by absolute path.

## T06 — Closing a party cleans up

**Depends on:** T02
**Status:** [x] done — #10

**What:** `guild party close [<party>]` works from a terminal once the session is gone; closing marks the party's quests done, dismisses its open asks, releases its claims and lists tracked PRs still open. `guild quest done <slug>` finishes a single quest.

## T07 — Party close applies the quest done gate

**Depends on:** T06
**Status:** [x] done — #95

**What:** `guild party close` refuses while an active quest of the party has tasks not done or epic drift, listing each quest and why; `--force` closes anyway and reports every such quest as closed with unfinished work.

## T08 — Quest done refreshes the SDD snapshot

**Depends on:** T07
**Status:** [x] done — #107

**What:** `guild quest done` and `guild party close` refresh the SDD snapshot of the quest project before judging drift, once per project on close; when the refresh fails they keep the stored snapshot and say it may be stale.

## T09 — One-line help for every command

**Depends on:** T08
**Status:** [x] done — #131

**What:** every subcommand and non-obvious flag has a one-line `help=`, so `guild --help` and `guild <command> --help` replace memorizing commands; internal commands are marked as such.

## T10 — Move tasks between quests

**Depends on:** T09
**Status:** [x] done — #165

**What:** `guild task move <quest>/<tid>[,<tid>...] --to <quest>` moves queued or blocked tasks to another active quest of the same project and epic, even one owned by another party, so a backlog can be split across parallel sessions; tasks with an open PR or a live claim stay. `guild quest add --epic` accepts no `--tasks` to open an empty quest that receives them. The board offers the same move on each queued or blocked task.

## T11 — Survive a deleted working directory

**Depends on:** T10
**Status:** [x] done

**What:** when the shell's working directory was deleted (for example a merged branch's worktree removed), commands and hooks resolve the project from the nearest existing parent of the shell's `PWD` or of the hook's `cwd` instead of crashing; without `PWD` the command fails with a clear message.

## T12 — Party close refuses open asks and open pull requests

**Depends on:** T11
**Status:** [x] done

**What:** `guild party close` also refuses while the party has an open ask or an open tracked PR, listing each ask and each PR (with its unseen review comment count) together with any quest problems in one message; `--force` keeps closing anyway, dismissing the asks. The web board has no party close action.

## T13 — State the ask length limits and when to read SDD from a git ref

**Depends on:** T12
**Status:** [x] done

**What:** `guild ask --help` states the question and context length limits, `GUILD.md` and the README repeat them, and the README warns that the SDD `root` mode reads a possibly stale checkout while `git_repo` + `git_ref` reads the fetched ref.

## T14 — Lint the code with a hash-pinned ruff

**Depends on:** T13
**Status:** [x] done

**What:** `ruff check .` passes on the whole repo with the rules in `ruff.toml` (pyflakes, import order, bugbear and the default error set), and CI runs it before the tests. Ruff installs only from `requirements-lint.txt`, pinned by version and the sha256 of every published wheel, so a swapped package fails the install. Findings are fixed in code: unused imports removed, exceptions raised inside `except` chained with `from`, and `zip` over same-length lists marked `strict=True`.

## T15 — Pin the CI actions by commit SHA

**Depends on:** T14
**Status:** [x] done

**What:** every `uses:` in `.github/workflows/` names an action by its full commit SHA with the release tag beside it, so a moved or hijacked tag cannot change what CI runs; `tests/test_ci_pins.py` fails on any tag or branch ref.

## T16 — Format the code with ruff

**Depends on:** T14
**Status:** [x] done

**What:** the whole repo is formatted with `ruff format` (line length 120 from `ruff.toml`), and CI runs `ruff format --check .` after the lint and before the tests, so unformatted code fails the build.

## T17 — Keep the pinned CI dependencies current with Dependabot

**Depends on:** T15
**Status:** [x] done

**What:** `.github/dependabot.yml` checks the GitHub actions and `requirements-lint.txt` monthly and proposes a bump only 14 days after a release, keeping the commit SHA and sha256 pins. `required-version` in `ruff.toml` stays, so a ruff bump fails CI until it is raised in the same branch.

## T18 — Manage the dev tools as a uv project

**Depends on:** T14, T17
**Status:** [x] done

**What:** `pyproject.toml` declares ruff and coverage in a `dev` dependency group by exact version and pins uv with `required-version`; `uv.lock` holds the sha256 of every published file and replaces `requirements-lint.txt`. CI installs uv through `astral-sh/setup-uv` (pinned by commit SHA, version read from `pyproject.toml`), runs `uv sync --locked` and the lint through `uv run`; Dependabot watches the `uv` ecosystem. A machine without pip or `ensurepip` can lint.

## T19 — uv 0.13.5 and a 7-day cooldown

**Depends on:** T18
**Status:** [x] done

**What:** `required-version` in `pyproject.toml` pins uv `==0.13.5`, the version Dependabot's `uv` job accepts, and `.github/dependabot.yml` waits 7 days after a release instead of 14 (ADR `20261101_seven-day-dependency-cooldown.md`).

**Acceptance:**
- [x] Both Dependabot ecosystems use `default-days: 7`.
- [x] README and the agent rules state 7 days.

## T20 — Move tasks to an open quest

**Depends on:** T10
**Status:** [x] done

**What:** `guild task move` accepts an open quest (no party) as destination; the moved tasks stay queued or blocked there until someone runs `guild quest take`. The board offers open quests in the move select, labeled `(open)`.

**Acceptance:**
- [x] The other move rules (same project, same epic, both active) still apply.
- [x] `GUILD.md` and `README.md` name an open quest as a valid destination.

## T21 — Discard and restore tasks

**Depends on:** T10
**Status:** [x] done

**What:** `guild task discard <quest>/<tid> --reason "..." [--force]` drops a task created by mistake, keeping its reason, author and date; `guild task restore` brings it back as queued. A discarded task is neither unfinished nor done: quest and party gates, progress totals, history, the board and free-task lists ignore it, and its tid is free for other quests. The web board has Discard and Restore actions.

**Acceptance:**
- [x] Discard refuses done, already discarded and adventurer-held tasks; active tasks, open PRs and live claims need `--force`.
- [x] `start`, `block` and `done` refuse a discarded task.
- [x] Drift flags a discarded task still listed in the epic's `tasks.md`.
- [x] `GUILD.md` and `README.md` describe both commands.

## T22 — uv 0.13.7

**Depends on:** T19
**Status:** [x] done

**What:** `required-version` in `pyproject.toml` pins uv `==0.13.7`, the version Dependabot's `uv` job now bundles, so its ruff update runs again (ADR `20261101_seven-day-dependency-cooldown.md`).

**Acceptance:**
- [x] `uv lock --locked` passes with uv 0.13.7.

## T23 — Move web action runners to commands/web_actions

**Depends on:** T22
**Status:** [x] done

**What:** The model builders and every web action runner move from `guild/webserver.py` into `guild/commands/web_actions.py`, with no behavior change; `webserver.py` keeps the routes, the request handler and the server lifecycle.

**Acceptance:**
- [x] `guild/webserver.py` calls the runners through the `web_actions` module.
- [x] Tests patch the commands at `guild.commands.web_actions`.

## T24 — Split hook guards out of commands/hook

**Depends on:** T23
**Status:** [x] done

**What:** The command guards move from `guild/commands/hook.py` into `hook_push.py`, `hook_guards.py` and `hook_edit.py`, with no behavior change; `hook.py` keeps the session lifecycle hooks and the helpers the guards share.

**Acceptance:**
- [x] `guild/cli.py` calls each guard through its own module.
- [x] Tests patch the guards at their new modules.

## T25 — Split terminal board rendering out of commands/board

**Depends on:** T24
**Status:** [x] done

**What:** The terminal rendering moves from `guild/commands/board.py` into `board_style.py`, `board_activity.py`, `board_asks.py` and `board_text.py`, with no behavior change; `board.py` keeps the web JSON model and the data helpers both views share.

**Acceptance:**
- [x] `guild/cli.py` calls the renderers through `board_asks` and `board_text`.
- [x] Tests reach each moved name at its new module.

## T26 — Move cli handlers and parsers to commands/cli_* (part 1)

**Depends on:** T25
**Status:** [x] done

**What:** The handlers and argparse builders of the setup, work and asks command groups move from `guild/cli.py` into `guild/commands/cli_setup.py`, `cli_work.py` and `cli_asks.py`, with the print helpers in `cli_common.py` and no behavior change; `_COMMAND_BUILDERS` stays in `guild/cli.py` with the same keys and order.

**Acceptance:**
- [x] Each moved handler sits in the same module as its parser builder.
- [x] `_COMMAND_BUILDERS` keeps its keys and order and points at the public builders.

## T27 — Move cli handlers and parsers to commands/cli_* (part 2)

**Depends on:** T26
**Status:** [x] done

**What:** The handlers and argparse builders of the remaining command groups move from `guild/cli.py` into `guild/commands/cli_people.py`, `cli_raids.py` and `cli_views.py` with no behavior change; `guild/cli.py` keeps `_COMMAND_BUILDERS`, the parser builders, the context helpers and the hook runners.

**Acceptance:**
- [x] Each moved handler sits in the same module as its parser builder.
- [x] `_COMMAND_BUILDERS` keeps its keys and order and points at the public builders.

## T28 — update.sh fast-forwards from origin/main, not FETCH_HEAD

**Depends on:** T27
**Status:** [x] done

**What:** `update.sh` fetches `origin main` and fast-forwards with `git merge --ff-only origin/main` instead of `git pull`, so a concurrent fetch that adds branches to `FETCH_HEAD` no longer fails the update with "Cannot fast-forward to multiple branches".

**Acceptance:**
- [x] `update.sh` fast-forwards main to `origin/main` when `FETCH_HEAD` lists more than one branch for merge.

## T29 — uv 0.14.0

**Depends on:** T28
**Status:** [x] done

**What:** `required-version` in `pyproject.toml` pins uv `==0.14.0`, the version Dependabot's `uv` job now bundles, so its updates run again (ADR `20261101_seven-day-dependency-cooldown.md`).

**Acceptance:**
- [x] `uv lock --locked` passes with uv 0.14.0.
