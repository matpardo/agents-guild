# Concepts

Back to the [README](../README.md).

The words guild uses, how it knows who is acting, and how work is planned before anyone starts it.

- [Glossary](#glossary)
- [Identity](#identity)
- [Quest board](#quest-board)

## Glossary

- **guild** — one install: the database and config on this machine (or
  person).
- **party** — a durable work lineage that survives session handoffs. Session
  names change; the party does not. Owns quests, PRs and claims.
- **adventurer** — one session doing one job on one project: a synced SDD
  task or a one-off repo change. No generations, no handoff; it ends with `guild
  adventurer done --pending`. Never owns a quest.
- **leader** — the live session of a party: zero or one. An attribute of
  `party`, not a command of its own.
- **generation** — one session of a party; a handoff or `guild revive` starts
  the next.
- **quest** — a party's current assignment: a slice of an epic, a whole epic,
  or a stream with no epic at all (e.g. "fix CI costs"). Owned by zero or one
  party; a quest no party owns is an open quest.
- **epic** — a planning unit owned by external docs/trackers; guild reads it
  and never writes to it.
- **task** — a step of an epic, or a step of a no-epic quest. Guild tracks
  its work state (queued/active/blocked/done), not its plan.
- **raid** — a named channel several parties join for a shared concern (e.g.
  CI), so a notice can reach exactly that audience. Exists while it has at
  least one active (non-expired) member; join/leave with `guild raid
  join|leave`, post to it with `guild notice create ... --to raid:<name>`.
- **brief** — what a fresh session reads: handoff, task, PR and asks.
- **outputs** — the files a session makes for the human, kept in one folder
  per party or adventurer (`guild outputs path`) and cleaned with the handoff
  retention.

## Identity

Guild finds out who is acting from the session, not from a login.

**Actor resolution.** `CLAUDE_CODE_SESSION_ID` (or, for hooks, the `session_id` field on stdin) → `leaders` table → party.

- An unbound session cannot write. It is refused with a hint to run `guild party start <name> --reason "<why>" --goal "<goal>" --done-when "<condition>"`, `guild adventurer start "<job>" --task <epic>/<tid> --reason "<why>"` or `guild party resume <party>`. Reads always work.
- No session id at all (a plain terminal) resolves to the actor `human`, unless the command runs under a Claude Code process (see the trust model below). It is allowed for `answer`, `dismiss`, `notice create|close|seen|unseen`, `merge-queue pin|unpin`, `main red|green`, `finding record`, `pr set`, the PR block and unblock buttons of `guild web`, and all reads. Commands that write a party's own work (`task`, `pr track`, `claim`, `raid`, `ask`, `handoff`, `quest`) refuse it.

**Project resolution.** A project is resolved from the current working directory against every project config's `paths` globs (first match wins, configs read in filename order). Commands that need a project fail clearly when none matches.

**Trust model.** Guild is single-user, same-OS-user software. Hook stdin (the `session_id`, `cwd` and `tool_input` JSON Claude Code writes) and the `CLAUDE_CODE_SESSION_ID` environment variable are trusted at face value, by design. Anything that can set that env var or write to that stdin already runs as the same local user as guild itself, so guild alone enforces no privilege boundary between local processes.

- One exception, on Linux: a command without a session id is refused when a Claude Code process is among its parents, so a session cannot act as the human by unsetting the variable.
- Guild is not a sandbox. The Claude Code Bash sandbox would add a boundary, at a daily cost: [Sandbox agent sessions](install.md#sandbox-agent-sessions) says when it is worth it.

**Names.** Party, quest and project names are validated against a slug rule (`^[A-Za-z0-9][A-Za-z0-9._-]*$`, no `..` anywhere) before they can become a filesystem path (handoff files, project config files). This is defense against path traversal, not an identity boundary. A party name is never reused: `party start` and `adventurer promote` refuse a name that any party ever had, closed parties included, so a name always means one party and its history (tasks per day, leaders, events).

## Dungeons

A dungeon is a long-lived tracker for one large effort that spans several quests, epics, tasks, PRs and cards, often across parties and over weeks. It links pieces and shows their state in one place. It never assigns work, takes a task or writes SDD files or tracker cards.

- **Pieces.** `quest`, `epic`, `task`, `pr`, `card` and `item`. A `task:<head>/<tid>` ref resolves `<head>` as a quest first, then as an epic of the dungeon's project. An item is a free note with a manual state: `todo`, `doing`, `waiting` or `done`. It is the only state a dungeon owns.
- **States.** Every piece shows one of `done`, `doing`, `blocked`, `waiting`, `todo` or `unknown`. A piece that no longer exists is `unknown`.
  - Task: a quest task maps `done`, `active` to doing, `blocked`, `queued` to todo; a discarded one is unknown. An SDD task covered by a quest takes the state and owner of the quest task; otherwise it is done when the SDD says so, else todo.
  - Quest: done when finished, else the roll-up of its tasks (all done is done, any doing is doing, any blocked is blocked, some done is doing, else todo). Its children are its tasks and the PRs tracked on it.
  - Epic: the same roll-up over its SDD tasks.
  - PR: merged is done, closed without merge is unknown, a manual external block is blocked, draft and converging are doing, ready is waiting.
  - Card: the status category of the synced card: done is done, new is todo, anything else is doing.
- **Owner.** The party of a quest, task or PR, `adventurer <n>` for a task or PR an adventurer holds, or none. A quest, epic, task or PR that is not done and has no owner counts as `no owner` in the progress line, nested pieces included. Items and cards have no owner and never count.
- **Asks and next step.** Open asks that reference a task, PR or card show as `ask #n`; a quest or epic shows its children's asks. The next step is the blocked reason, else the open asks, else what a PR waits on.
- **Cleared.** `guild dungeon clear` ends a dungeon and freezes it.
- **Hints.** `guild quest add` and `guild task add` tell when an open dungeon already covers the new piece or list the open dungeons to link it to. `guild dungeon suggest` proposes groups worth a dungeon, but only the human decides to create one.
- **Order and verdict.** `guild dungeon show` lists the pieces in dependency order: a quest that runs after another linked quest (`guild quest order`) comes after it and shows `after <quest>`. A `verdict:` line under the progress says whether the open pieces can run in parallel or call for a raid: `raid` when an open quest of one owner runs after an open quest of another owner, or when open PRs of two owners touch the same file; otherwise `parallel`. The reason names the quests or the PRs and the file.
- **Statusline and party card.** A session sees which open dungeon holds its work (`▣ <slug>`, `▣ —` when none) and the first promised loot of its quest in progress (`⟶ <kind>: <text>`); the web party card shows the same as a `dungeon:` line.
- **Tree.** `guild dungeon show <slug> --tree` prints the pieces with a glyph per state and their children (a quest shows tasks and PRs, an epic its tasks); `--open` hides what is done.

### Web dungeons

The `dungeons` view lists every dungeon of the registered projects (`dungeons` in `/api/board`, the same data as `guild dungeon show`), open ones first. The trees and suggestions are rebuilt only when a new event was recorded since the last poll; otherwise the server reuses the previous result. Each dungeon is a compact card, collapsed by default: click its header to expand it. The header shows the title, slug and project, a progress bar, a chip per non-empty state and the number of pieces with no owner in the whole tree. The expanded card shows the goal, done-when, the verdict line (highlighted when it is a raid), the filters, a one-line legend of the state glyphs, the tree, the link form and `Clear dungeon`. A row holds the state glyph (its tooltip names the state), the kind, the ref, the title, the owner as a party-colored pill (`no owner` as a warning pill) a small progress bar with `done/total`, `after <quest>` and `waits on <next step>`; `▸`/`▾` collapse a branch. Clicking a piece opens its detail: owner, open asks (each links to the asks view), next step, note, who added it, and, on an open dungeon, the state select of an item and `Unlink` for a top-level piece. Two filters keep matching pieces and their ancestors: state (`open` by default, `all` or one state) and owner (`all`, `no owner` or one owner). The sidebar `dungeons` entry shows `N need attention` when N open dungeons have a blocked or an ownerless piece. An open quest on the quest board shows `dungeon: <slug>, ...`.

The collapsed card adds a `loot <dropped>/<total>` chip when the dungeon or its linked quests carry loot, and a quest row shows its own `loot <dropped>/<total>`. The expanded card lists the loot grouped by kind (`unlocks`, `removes`, `delivers`), each with `◆` (dropped) or `◇` (promised) and its source. On an open dungeon each dungeon loot has a `Mark dropped`/`Mark promised` button and `Discard` (it asks a reason); a quest loot has only `Discard`, because its state follows the quest. An `Add loot` form (kind and text) adds loot to the dungeon. An open quest on the quest board lists its loot with the same `Discard` and `Add loot`. Loot text is shown literally.

The `suggestions (N)` block is closed by default; each suggestion line has a `New dungeon` button that opens the `new dungeon` form (closed by default) with the suggestion's project selected.

An open dungeon can be edited: add one (project, slug, title, goal, done-when), link a piece (pick a kind, type or pick a ref from the datalist of known quests, epics, tasks and PRs, and add a note for items), unlink a top-level piece, set the state of an item and clear it. Clearing a dungeon with open pieces asks for confirmation and then forces it. A cleared dungeon shows no actions. The routes call the same functions as the CLI:

- `POST /api/dungeons/add` (body `{"project", "slug", "title", "goal", "done_when"}`)
- `POST /api/dungeons/<slug>/link` (body `{"ref", "note"}`, `note` a string or `null`)
- `POST /api/dungeons/<slug>/unlink` (body `{"ref"}`)
- `POST /api/dungeons/<slug>/set-item` (body `{"ref", "state"}`)
- `POST /api/dungeons/<slug>/clear` (body `{"force": true|false}`)
- `POST /api/loot/add` (body `{"owner": "quest:<slug>|dungeon:<slug>", "kind", "text"}`)
- `POST /api/loot/<id>/set` (body `{"state"}`) and `POST /api/loot/<id>/discard` (body `{"reason"}`)

A refusal answers `422` with the message, a wrong type `400`.

## Loot

Loot is a typed outcome statement attached to a quest or a dungeon: what finishing it gives back.

- **Kinds.** `unlocks` (something now possible), `removes` (something that no longer happens) and `delivers` (an artifact).
- **States.** `promised` until it is `dropped`. A quest loot is derived when read: it is `dropped` once the quest is done and is never stored or updated. A dungeon loot is stored and set by hand with `guild loot set`.
- **Discarded.** `guild loot discard` hides a loot from every list.
- **Roll-up.** `guild dungeon show` marks a quest with `loot <dropped>/<total>` and ends with a `Loot` block grouped by kind: the dungeon loot plus the loot of its directly linked quests, each with a glyph (`◆` dropped, `◇` promised) and its source. `guild dungeon list` shows `loot <dropped>/<total>`. The brief lists the promised loot of the party quests, `guild quest done` lists what dropped, and the final report lists the loot dropped by the party quests.
- **Declare it.** `guild quest add --loot "<kind>:<text>"` records the loot with the quest; `guild loot add` adds one later.

## Quest board

Plan work before any party exists. `guild quest add <slug> --open ...` creates a quest with no party, from the human's terminal, a party or an adventurer. It runs the same checks as a plain `quest add`: the epic and tasks must be synced, and a task another quest, claim or adventurer holds is refused. A task inside an open quest counts as taken for every other quest, `task add` and claim.

### Commands

- `guild quest board [--project <name>]` lists the open quests and, per synced epic in SDD order (done and archived epics skipped), the tasks no quest covers, no claim holds, no adventurer holds and SDD does not mark done.
- `guild quest take <slug>` gives an open quest of the session's project to its party. A task an adventurer holds stays with the adventurer: `guild next` skips it and `task start` refuses it until `adventurer done`.
- `guild quest order <slug> --after <other>` makes a quest wait for another quest of the same party; `--no-after` clears it. `guild next` skips a quest until the one it runs after is done, and the board and the brief show `quest order: current → next`. A predecessor that is released or done stops blocking. With several independent chains, the current quest is the head of one chain.
- `guild quest release <slug>` returns the quest to the board. The owner only, and only while every task is queued with no open PR and no claim.
- `guild board` prints a `QUEST BOARD` block per such project: each open quest with its task count and dates and the number of free tasks per epic.

### Who left a quest

A quest remembers who left it: the party or adventurer that ran `quest add --open`, or the party that released it (nothing when the human created it). Quests created before this existed have no author.

- `guild quest board` and the web quest board print `left by <name>` on each open quest, so parked follow-ups stay visible after the party closes.
- The party block of `guild board` and of the web board lists what the party left, as `left: <slug> — <title> (no party yet | taken by <party> | done)`. The final report uses the same list.

### What `guild next` says

- A party that has a quest, no unfinished task in its quests and no open tracked PR gets `own work done: check done-when "<text>", then guild party close or report to the dev` (without the `check done-when` part when the party has none).
- `guild next` never offers an open quest: it could belong to the work of another active party.
- `guild next --all` also lists every open quest of the project, oldest first, for information only, as `open quest <slug> — <title> (left by <name>)` (`no author` when none). `guild quest take` runs only when the human points at a quest.
- A party with a blocked task still gets `nothing actionable` plus the blocked lines, and so does a party with no quest yet.

### Adventurer tasks

An adventurer always starts on a task (`adventurer start --task`, required except for health jobs). The task is one of:

- A synced SDD task `<epic>/<tid>`.
- A new task the PR adds to an epic already synced (`guild drift` reports `adventurer task not in SDD` if it is still missing after the PR merged).
- `<quest>/<tid>` of a no-epic open quest (`guild quest add <slug> --open --no-epic --tasks T01 --titles "..."` when the project has no SDD).

`adventurer done` marks that task done and closes the quest with its last task; the final report then prints `quest <slug> done`.

### Dates

Quests and quest tasks show when they were created and, if they changed later, when they last changed, as `created 2026-10-24 09:15 · updated 2026-10-24 11:02` (local time, minute precision; just `created …` while nothing changed). The label appears on open quests, on the quests and tasks of a party in `guild board` and in the web (`dates` in the quest and task models, `null` when unknown). The web prints one relative age (`updated 5h ago`) and keeps the absolute label in the `title` tooltip.

- A quest changes when it is taken, released, done or closed with its party, or when a task is added or moved.
- A task changes when it starts, blocks, finishes or moves.

The same label appears on:

- Tracked PRs: tracked, then last activity (a change of lifecycle, waits, flags or synced state, not a sync with nothing new).
- Claims, in `guild claims` and the claims line of a party: claimed, then last renewal.
- Each party: first leader start, then last handoff, resume or close.
- Asks: created, then answered, in `guild asks`, `guild asks --all`, `--answered` and the web, replacing the old `answered:` line.
- Adventurers: started, then done, in `guild board` and the web. `guild adventurers <id>` prints started and done in local time.

The web model carries it as `dates` in the PR, claim, party, ask and adventurer entries (`null` when unknown). The party `started` key, the `started` key of the adventurer model and the `answered` key of the answered-ask model are replaced by `dates`.

### Web quest board

The web board has a `quest board` section for every registered project with synced epics or open quests, even with no party (`quest_boards` in `/api/board`: `name`, `open_quests`, `free_tasks` per epic and the active `parties` of the project).

- Each open quest lists its tasks (an adventurer-held task is marked) with a party select and `Assign`.
- Each epic with free tasks has a checkbox per task, a slug, a title, a dungeon select (`no dungeon` or an open dungeon of the project, from `dungeons` in the quest board model) and `Create open quest`.
- A party card shows `Release` on a quest whose tasks are all queued with no open PR or claim (`releasable` in the quest model).

The routes call the same functions as the CLI:

- `POST /api/quests/create-open` (body `{"project", "slug", "title", "epic", "tasks": ["T01", ...], "dungeon": "<slug>" | null}`)
- `POST /api/quests/<slug>/take` (body `{"party"}`)
- `POST /api/quests/<slug>/release` (body `{}`)

A refusal answers `422` with the message, a wrong type `400`.
