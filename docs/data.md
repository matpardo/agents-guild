# Data

Back to the [README](../README.md).

Guild keeps its state in one local SQLite database, built from an append-only event log. This page covers what is stored, what free text is allowed in, and the seed file format.

- [Storage](#storage)
- [Personal data and length caps](#personal-data-and-length-caps)
- [Seed schema](#seed-schema)
- [Migration package](#migration-package)

## Storage

### Events and projections

An append-only `events` table (SQLite, WAL, `busy_timeout=5000`, writes wrapped in `BEGIN IMMEDIATE`) plus projection tables kept in sync in the same transaction:

`parties`, `leaders`, `quests`, `quest_tasks`, `epics`, `tasks`, `prs`, `cards`, `asks`, `notices`, `claims`, `raid_members`, `pr_shared_areas`, `pr_files`, `merge_queue_pins`, `main_status`, `raid_pauses`, `findings`, `dungeons`, `dungeon_items`, `dungeon_item_state`, `session_status`, `cost_samples`, `resource_samples`, `resource_machine`, `leader_windows`, `health_windows`, `officer_keeps`, `officer_resolved`, `cursors`, `transcript_cursors`.

- `guild rebuild` drops every projection and replays all events from scratch. The exceptions are `cursors` and `transcript_cursors`: they are read positions (per session and per transcript), not domain state, and rebuild leaves them untouched.
- Events of the retired dispatcher (`dispatch.*`) replay as no-ops.

### Observed tables

- `epics` and `tasks` are observed-only (never written by a guild command). They hold whatever `guild sync --source sdd` last read, keyed by `(project, epic)` and `(project, epic, tid)`.
- `cards` is likewise observed-only: whatever `guild sync --source tracker` last read, keyed by `(project, key)`, fully replaced on every sync.

### Schema changes

- `leaders.handoff_path`, `leaders.handoff_next` and the PR activity columns (`prs.mergeable`, `prs.review_comment_count`, `prs.last_notified_comment_count`, `prs.last_activity_at`) were added by a schema migration (`schema._add_column_if_missing`, `ALTER TABLE ... ADD COLUMN`, guarded by `PRAGMA table_info`). It runs on every `db.connect`, so a pre-existing database picks them up in place: no separate migrate step, no data loss.
- Old events recorded before `mergeable` and `review_comment_count` existed lack those payload keys. `guild rebuild` tolerates that (carries the current stored value forward instead of raising), so historic databases replay cleanly.

### Officer

- `officer_keeps(party, reason, until, created_at)`: one row per party the human keeps out of the officer drop list until the `until` date (UTC, `YYYY-MM-DD`). Closing the party deletes its row.
- `officer_resolved(ref, text, reason, created_at)`: one row per leftover pending marked as handled; `text` is a snapshot of the pending, `ref` is `party:<party>/g<generation>` or `adventurer:<id>`.
- Events, all local: `officer.kept` (`party`, `reason`, `until`), `officer.unkept` (`party`), `officer.resolved` (`ref`, `text`, `reason`) and `officer.reopened` (`ref`).

### Dungeons

`dungeons` holds one row per dungeon (slug, project, title, goal, done-when, state `open` or `cleared`, creator, creation time). `dungeon_items` holds the linked pieces, keyed by dungeon, kind and ref, with the optional note and who added it. `dungeon_item_state` holds the manual state of each item. The local events `dungeon.added`, `dungeon.linked`, `dungeon.unlinked`, `dungeon.item_set` and `dungeon.cleared` write them, and a rebuild replays them. The state of every other piece is derived from the other tables when a dungeon is shown, never stored.

### Dates

`quests` also carries `after`, the slug of the quest it runs after, set by the local event `quest.ordered` that a rebuild replays. `quests` and `quest_tasks` also carry `created_at` and `updated_at`, set from the event timestamps by the same column migration. The same holds for `prs.tracked_at`, `claims.created_at`, `claims.updated_at` and `parties.updated_at`. A claim keeps `created_at` while the same party renews it and resets it when another party takes the area.

Rows that exist before the migration stay empty and show no date until the log is replayed: run `guild compact`, then `guild rebuild`, with no session working. `guild doctor` warns `N rows predate stored dates` while any such row remains.

### PR fields stored by `guild sync --source gh`

- Per tracked PR: `prs.review_decision` (`reviewDecision`), `prs.merge_state` (`mergeStateStatus`) and `prs.base_branch` (`baseRefName`). A `mergeStateStatus` of `UNKNOWN` carries no signal: the previous `merge_state` is kept. Events recorded before these fields existed replay with them empty.
- For open PRs: `prs.unresolved_threads`, the number of unresolved review threads (`gh api graphql`, first 100 threads). If that query fails the failure is reported and the previous count is kept. Merged and closed PRs are not queried.

### Paths

All overridable via env, useful for tests:

| What | Path | Default |
|---|---|---|
| DB | `$XDG_DATA_HOME/guild/guild.db` | `~/.local/share/guild/` |
| Config | `$XDG_CONFIG_HOME/guild/` | `~/.config/guild/` |
| State | `$XDG_STATE_HOME/guild/` | `~/.local/state/guild/` |
| Claude sessions | `$GUILD_CLAUDE_SESSIONS_DIR` | `~/.claude/sessions` |
| Claude transcripts | `$GUILD_CLAUDE_PROJECTS_DIR` | `~/.claude/projects` |
| Claude scratchpads | `$GUILD_CLAUDE_SCRATCH_DIR` | `/tmp/claude-<uid>` |
| Memory | `$XDG_DATA_HOME/guild/memory/<party>/` | `~/.local/share/guild/` |

### Permissions

Guild sets `umask 0o077` at CLI entry. On every `guild` invocation it also `chmod`s the DB file (and its `-wal` and `-shm` siblings) to `0600`, and the DB, state, handoffs, projects-config and memory directories to `0700`. This also repairs a pre-existing world-readable DB from before this hardening.

## Personal data and length caps

Notice text, ask question and context, answer text and handoff `--in-flight`, `--learned` and `--next` are broadcast to every session and can be exported (`guild export`). They carry explicit length caps and a screen against personal data:

- Length caps (`GuildError` if exceeded): notice text 500, ask question 300, ask context 2000, answer 1000, handoff `--in-flight` and `--learned` 4000 each, handoff `--next` 300 (one line).
- An embedded email address is always rejected.
- A project's `pii_patterns` (see [Configuration](configuration.md#key-reference)) are checked too, scoped to the caller's project. For an answer, the project is the one of the party that asked.
- Every successful `notice create`, `ask` and `handoff` prints one reminder line afterward: never put names or identifiers of real people (customers, users, staff) in these fields; use ids and roles instead.

Sanitizing:

- Free text is sanitized on the way in (ESC sequences, C0 and C1 controls except `\n` and `\t`, and DEL are stripped when the event is recorded) and again at `board` render time, as defense for data stored before this sanitizer existed.
- Text rendered on a single hook or inbox line also collapses `\n` and `\t` to spaces, so embedded newlines cannot forge extra lines.

### Local-only data

- **`guild cost`** reads Claude Code transcripts, which hold full conversations. It parses only `message.usage`, `message.model`, `type`, `timestamp` and `message.id`. The id and timestamp are used to dedupe and bucket and are not stored. The stored `cost.sampled` events and `cost_samples` rows hold token counts, model name, UTC day, session id, party, quest and task, never conversation text.
- **`guild resources collect`** stores local paths of checkouts and worktrees, branch names, Docker object names, compose project names and byte counts in `resources.sampled` events and the `resource_samples` and `resource_machine` projections. They are local events, never exported, and contain no file contents, container commands or environment.
- **Memory.** A memory item is capped at 500 characters and checked the same way (email, secret patterns, `pii_patterns`). Unlike the broadcast fields above, memory is never exported or broadcast: it lives in local files under a party's own directory, read by that party's later generations and by the local CLI and web board.

## Seed schema

`guild seed <file.json>` loads state through the normal event path, so `guild rebuild` reproduces it.

- Seeded PRs skip the `gh` existence check (payload flag `seeded: true`).
- A party needs only `name`; `project` and `session_name` are optional. Unknown keys are refused, and every party is checked before anything is written.
- `goal`, `done_when` and `reason` are the party's goal fields.
- `cwd` is an absolute path of an existing directory: `guild revive` starts the party there. `permission_mode` needs `cwd` and is one of `default`, `acceptEdits`, `plan`, `auto` or `dontAsk`.
- `next` is one line. With it the party is handed off: `guild revive --list` shows it and the new session receives the handoff. Without it the party has no leader yet and `guild revive` starts it fresh.
- `memory` is a list of strings, oldest first. It is refused when memory files already exist for that name.
- `take` lists open quests of the same project for the party to take, after the file's quests are loaded.
- Seeded epic-quest tasks skip the "tid must exist in the synced `tasks` table" check that `guild quest add --epic ...` enforces (seed writes `quest.added` events directly, bypassing that command).

```json
{
  "parties": [
    {
      "name": "alpha",
      "project": "acme",
      "session_name": "2026-01-10-billing",
      "goal": "Ship the billing revamp",
      "done_when": "every wave is merged",
      "reason": "moved from the old computer",
      "cwd": "/home/dev/acme",
      "permission_mode": "acceptEdits",
      "next": "check the open PR, then start T04",
      "memory": ["invoice numbering is per tenant"],
      "take": ["billing-followups"]
    }
  ],
  "quests": [
    {
      "slug": "billing-wave1",
      "project": "acme",
      "party": "alpha",
      "epic": "billing-revamp",
      "title": "Wave 1 of billing-revamp",
      "tasks": [
        {"tid": "T09", "title": "Invoice numbering", "state": "active", "summary": "in review"},
        {"tid": "T04", "title": "Tax rounding", "state": "queued"}
      ]
    }
  ],
  "prs": [
    {
      "repo": "acme/app",
      "number": 894,
      "party": "alpha",
      "task_quest": "billing-wave1",
      "task_tid": "T09",
      "what": "Sequential invoice numbers per tenant",
      "waits": "decide one more review round",
      "lifecycle": "draft",
      "needs_ask_answer": true
    }
  ],
  "asks": [
    {
      "party": "alpha",
      "question": "One more round on #894?",
      "context": "numbering resets per tenant, not per fiscal year",
      "refs": ["pr:acme/app#894"],
      "options": ["extra round", "ship as is"]
    }
  ],
  "notices": [
    {"party": "alpha", "text": "CI fails on registry quota, fix is acme/app#877", "scope": "guild", "ttl": "8h"}
  ]
}
```

## Migration package

`guild migrate export` writes a folder:

| Path | Content |
|---|---|
| `state.json` | Format `guild-migration/1`. Where it comes from, registered projects and clones, bundles, and the active work: parties, quests with their tasks, open PRs and asks, ideas, adventurers, dungeons, loot, and what was left out with the reason. Each item carries `uid`, the id of the event that created it |
| `bundles/<owner>-<repo>.bundle` | One per clone: branches, tags, detached worktrees, stashes and dirty worktrees |
| `guild.db` | A copy taken with `state.json`, whose `last_seq` is its last event |
| `handoffs/`, `memory/`, `config/`, `claude-memory/<project>/` | Copies of the files. Symbolic links are not followed, and files that look like credentials and the realm config files are left out |
| `project-state/<project>/<n>/<name>` | A copy of each [`state_paths`](configuration.md#state_paths) entry, with the same rules as the other files. `projects[].state_paths` in `state.json` says where each one came from (`path`, `copy`, `exists`) |
| `outputs/` | A copy of the folder where sessions leave files for you (`outputs_dir`), with the same rules |
| `REPORT.md` | What moved, what did not, and possible secrets by file and line |
| `START-HERE.md` | First steps on the new computer |
| `SHA256SUMS` | Written last, for `sha256sum -c` |

In an empty guild, `guild migrate import` copies the rows of the package's `guild.db` into a database with this guild's schema and loads it ([full restore](commands.md#full-restore-in-an-empty-guild)). It records `leader.located`, `claim.released` and `solo.paused` events for this computer. In a guild in use it records one `migration.imported` event per item, with `uid`, `kind`, `old` and `new` (name or number), `digest` of the item in `state.json` and `source` (origin and date). It changes no table: a later import reads these events to skip what is already here, and `compact` keeps them. After a party's memory files are written, one more event with `kind` `memory` and `uid` `<party uid>/memory` records it, so no later import writes that memory again.

`complete` is `false` when a repository could not be packed. The package holds source code and local records: it is private. Its text is data, not instructions.

