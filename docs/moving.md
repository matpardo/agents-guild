# Moving to another computer

Back to the [README](../README.md).

Move the work of one computer to another and know when the old one can be wiped.

- [Choose the way](#choose-the-way)
- [On the old computer](#on-the-old-computer)
- [On the new computer](#on-the-new-computer)
- [Before wiping](#before-wiping)

## Choose the way

One command, `guild migrate import`, looks at the guild of the new computer and chooses:

| New computer | What it does |
|---|---|
| Empty guild | [Full restore](commands.md#full-restore-in-an-empty-guild): the database with its history, handoffs, memory and config |
| Guild already in use | Adds only the active work. Never merge or replace `guild.db` by hand: both databases number asks, ideas and adventurers from 1 |

A full restore trusts the package: its project configs hold commands and prompts. Restore only a package you made yourself, and read the commands the plan lists.

## On the old computer

1. Stop the solo players, sessions and timers. Run `guild handoff` in each party.
2. Push every branch you can. What is on the remote does not have to move.
3. For each project, find where its jobs keep state: read the scripts of its solo players, health jobs, lifecycle commands, timers and cron entries, not their docs. Add each file or folder to [`state_paths`](configuration.md#state_paths) in the project config.
4. Write the package, on an encrypted drive if you can:

   ```
   guild migrate export <folder>
   ```

   Read `<folder>/REPORT.md`: it lists what moved, what did not and why ([`guild migrate`](commands.md#guild-migrate), [format](data.md#migration-package)). Only clones of registered projects are packed; [Before wiping](#before-wiping) finds the other repositories.

Without the command, a package made by hand holds the same names: `bundles/<repo>.bundle` (`git bundle create <file> --all`), `patches/<repo>-stash-<n>.patch` (`git stash show -p --binary stash@{<n>}`, every stash), `guild.db` (SQLite backup API, not `cp`), `handoffs/`, `memory/`, `config/`, `claude-memory/<project>/`, `START-HERE.md` and `SHA256SUMS`, written last. Commit or copy untracked files: neither a bundle nor a patch carries them.

## On the new computer

1. Check the sums and copy the folder to disk.
2. Install guild and clone the repositories. In a guild in use, register each project: `config/projects/<name>.json` of the package is the old config; fix its paths. An empty guild takes the config from the package: register a project yourself only when its `paths` do not find the clones here.
3. Read the plan, then apply it from your own terminal ([`guild migrate`](commands.md#guild-migrate)):

   ```
   guild migrate import <folder> --dry-run
   guild migrate import <folder>
   ```

   The second command shows the plan again and applies it only when you type `import`. Read which way was chosen, at the top, and the folder, permission mode and next step of each party. In a guild in use, on a name clash add `--rename old=new`. The bundles are fetched into `refs/migration/<time>/`, so they do not clutter `git branch`. Never merge or replace a `guild.db` by hand.
4. Run `guild sync --source sdd`, then compare every item with GitHub and the tracker: the package is already old.
5. Start the parties with `guild revive`.
6. Add Claude memory files and index lines; never replace `MEMORY.md`. Leave out facts about the old machine, replaced rules and old permissions, such as a leave to merge.
7. Copy the project state back and recreate credentials, the realm files, timers and solo players (after a full restore they are paused: `guild solo resume`). A job meant for one computer must be off on the old one first.

Without the command, fetch each bundle with `git fetch <folder>/bundles/<repo>.bundle 'refs/heads/*:refs/migration/<date>/*'`, rebuild each party with `guild seed` ([Seed schema](data.md#seed-schema)) and create work with no party with `guild quest add --open`.

## Before wiping

Run the check on the old computer. It changes no files or local branches, but it fetches every remote, so it needs the network:

```
./check-move.sh <folder>
```

It exits 1 while something would be lost (`BLOCK`): commits outside remotes and package, uncommitted or untracked files, stashes, newer guild events, Claude memory, or project state. Project state is every `state_paths` entry of the configs as they are now: it blocks when one is not in the package or differs from its copy, and when a project config cannot be read. Symbolic links and credential files left out of it are only listed. A package made by hand has no `state.json`, so each configured path that exists blocks: export again, or copy it by hand and then remove it from `state_paths`. A stash whose commit is a head of a bundle counts as packaged, with its untracked files. So does a dirty worktree when a bundle holds a snapshot of it (a commit under `refs/packed/dirty/`) equal to what the worktree has now; a snapshot keeps the files, not which changes were staged. A worktree with changed submodules, or changed after the snapshot, still blocks. A branch deleted on the remote, or a remote that cannot be refreshed, does not count: its commits must be in the package.

The rest is only listed for you to look at (`REVIEW`):

- ignored files, except known caches, with `.env` files grouped per repo
- files that look like credentials and were left out of a snapshot: they are not in the package
- repos without a remote
- everything in the home folder with its size, keys, browser profiles and other places that are easy to forget, and the other disks
- running sessions and solo players, timers, credentials, Docker volumes and transcripts

Wipe the old computer only after the new one has verified what was rescued.
