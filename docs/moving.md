# Moving to another computer

Back to the [README](../README.md).

Two commands move the active work: `guild migrate export` on the old computer and `guild migrate import` on the new one. Both are also in the `move` view of the web board. [`guild migrate`](commands.md#guild-migrate) has every rule.

- [Before you start](#before-you-start)
- [Export](#export)
- [Check the package](#check-the-package)
- [On the new computer](#on-the-new-computer)
- [By hand afterwards](#by-hand-afterwards)
- [Before clearing the drive or wiping](#before-clearing-the-drive-or-wiping)

## Before you start

1. Stop the solo players (`guild solo stop --all`) and timers, and confirm it with `guild solo list`.
2. Run `guild handoff` in each party and close the sessions.
3. Push every branch you can. What is on the remote does not have to move.
4. For each project, find where its jobs keep state: read the scripts of its solo players, health jobs, lifecycle commands, timers and cron entries, not their docs. Add each file or folder to [`state_paths`](configuration.md#state_paths) in the project config.
5. If sessions help on both computers, let only one side ask you questions.
6. Use an encrypted drive with room to spare: the package holds source code and private records.

## Export

```
guild migrate export <folder>
```

Read `<folder>/REPORT.md`: it lists what moved, what did not and why ([format](data.md#migration-package)). Only clones of registered projects are packed.

Without the command, a package made by hand holds the same names: `bundles/<repo>.bundle` (`git bundle create <file> --all`), `patches/<repo>-stash-<n>.patch` (`git stash show -p --binary stash@{<n>}`, every stash), `guild.db` (SQLite backup API, not `cp`), `handoffs/`, `memory/`, `config/`, `claude-memory/<project>/`, `START-HERE.md` and `SHA256SUMS`, written last; copy untracked files too, then on the new computer fetch each bundle into `refs/migration/<date>/`, rebuild each party with `guild seed` ([Seed schema](data.md#seed-schema)) and create work with no party with `guild quest add --open`.

## Check the package

On the old computer, from the guild clone:

```
./check-move.sh <folder>
```

It changes no files or local branches, but it fetches every remote, so it needs the network. It exits 1 while something would be lost (`BLOCK`): commits outside remotes and package, uncommitted or untracked files, stashes, newer guild events, Claude memory, project state, or files sessions made for you.

- Project state is every `state_paths` entry of the configs as they are now: it blocks when one is not in the package or differs from its copy, and when a project config cannot be read. Symbolic links and credential files left out of it are only listed. A package made by hand has no `state.json`, so each configured path that exists blocks: export again, or copy it by hand and then remove it from `state_paths`.
- A stash whose commit is a head of a bundle counts as packaged, with its untracked files. So does a dirty worktree when a bundle holds a snapshot of it (a commit under `refs/packed/dirty/`) equal to what the worktree has now; a snapshot keeps the files, not which changes were staged. A worktree with changed submodules, or changed after the snapshot, still blocks.
- A branch deleted on the remote, or a remote that cannot be refreshed, does not count: its commits must be in the package.

The rest is only listed for you to look at (`REVIEW`):

- ignored files, except known caches, with `.env` files grouped per repo
- files that look like credentials and were left out of a snapshot: they are not in the package
- repos without a remote
- everything in the home folder with its size, keys, browser profiles and other places that are easy to forget, and the other disks
- running sessions and solo players, timers, credentials, Docker volumes and transcripts

## On the new computer

1. Copy the folder to disk and run `sha256sum -c SHA256SUMS` inside it.
2. Clone the repositories and install guild. In a guild in use, register each project: `config/projects/<name>.json` of the package is the old config; fix its paths. An empty guild takes the config from the package: register a project yourself only when its `paths` do not find the clones here.
3. Preview, then apply from your own terminal:

   ```
   guild migrate import <folder> --dry-run
   guild migrate import <folder>
   ```

   The second command shows the plan again and applies it only when you type `import`. In the web board, `Preview` shows the same plan and `Apply` asks for the same word. Read which way was chosen, at the top, and the folder, permission mode and next step of each party.
4. Run `guild sync --source sdd` and compare every item with GitHub and the tracker: the package is already old.
5. Start the parties with `guild revive`.

The import chooses the way by looking at this guild:

| This guild | What the import does |
|---|---|
| Empty | [Full restore](commands.md#full-restore-in-an-empty-guild): the database with its history, handoffs, memory and config |
| Already in use | Adds only the active work, replacing and renumbering nothing. On a name clash add `--rename old=new`, or the renames field of the web |

In both, the bundles are fetched into `refs/migration/<time>/`, so they do not clutter `git branch`.

- **Restore only a package you made yourself.** A full restore trusts it: its project configs hold commands and prompts. Read the commands the plan lists.
- **Never merge or replace a `guild.db` by hand:** both databases number asks, ideas and adventurers from 1.
- **Old permissions do not carry over**, such as a leave to merge.

## By hand afterwards

- Recreate credentials, the realm files and timers: they are never in a package.
- Recreate the solo players, or resume them after a full restore, which leaves them paused (`guild solo resume`). A job meant for one computer must be off on the old one first.
- Add Claude memory files and index lines; never replace `MEMORY.md`. Leave out facts about the old machine and replaced rules.
- Apply the config a guild in use left out: the plan says where it is.
- Copy back the files sessions made for you and the project state: the plan says from where to where. In a guild in use, do not copy an `adventurer-<n>` folder under its old name: the number may be another adventurer here, and its folder is cleaned with it.

## Before clearing the drive or wiping

Files on a drive can change after the first copy, so compare once more.

1. On the old computer, run `./check-move.sh <folder>` again.
2. On the new one, compare the copy on disk with the drive:

   ```
   cmp <drive>/SHA256SUMS <copy>/SHA256SUMS && (cd <copy> && sha256sum -c --quiet SHA256SUMS)
   ```

Clear the drive or wipe the old computer only when both pass and the new one has verified what was rescued.
