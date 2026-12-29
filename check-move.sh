#!/usr/bin/env bash
set -uo pipefail

if [ $# -ne 1 ] || [ ! -f "$1/SHA256SUMS" ]; then
  echo "usage: $0 <package folder with SHA256SUMS>" >&2
  exit 2
fi
package=$(cd "$1" && pwd)
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
blocking=0

block() { blocking=$((blocking + 1)); echo "  BLOCK  $*"; }
review() { echo "  REVIEW $*"; }

packaged_commits=$(for bundle in "$package"/bundles/*.bundle; do
  [ -f "$bundle" ] && git bundle list-heads "$bundle"
done | cut -d' ' -f1 | sort -u)

stash_is_packaged() {
  local repo=$1 entry=$2 patch content
  content=$(git -C "$repo" stash show -p --binary "$entry" | sha256sum)
  for patch in "$package"/patches/*.patch; do
    [ -f "$patch" ] && [ "$(sha256sum < "$patch")" = "$content" ] && return 0
  done
  return 1
}

check_repo() {
  local repo=$1 known=() commit pending worktree status entry
  echo "- $repo"
  while read -r commit; do
    [ -n "$commit" ] && git -C "$repo" cat-file -e "$commit^{commit}" 2>/dev/null && known+=("$commit")
  done <<< "$packaged_commits"
  if ! pending=$(git -C "$repo" rev-list --count --exclude=refs/stash --all --not --remotes "${known[@]}"); then
    block "cannot read the history of $repo"
    return
  fi
  [ "$pending" -gt 0 ] && block "$pending commits are neither on a remote nor in the package"
  while read -r worktree; do
    [ -d "$worktree" ] || continue
    if ! status=$(git -C "$worktree" status --porcelain); then
      block "cannot read the status of $worktree"
      continue
    fi
    [ -n "$status" ] && block "$(wc -l <<< "$status") uncommitted or untracked files in $worktree"
  done < <(git -C "$repo" worktree list --porcelain | sed -n 's/^worktree //p')
  while read -r entry; do
    [ -n "$entry" ] || continue
    stash_is_packaged "$repo" "$entry" || block "$entry is not in the package"
    git -C "$repo" rev-parse -q --verify "$entry^3" > /dev/null && block "$entry also holds untracked files"
  done < <(git -C "$repo" stash list --format=%gd)
}

late_events() {
  python3 -I - "$data_home/guild/guild.db" "$package/guild.db" <<'PY'
import sqlite3
import sys

live = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
copied = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro&immutable=1", uri=True)
last = copied.execute("select coalesce(max(seq), 0) from events").fetchone()[0]
query = "select count(*) from events where seq > ? and kind not like '%.sampled' and kind not like '%.synced'"
print(live.execute(query, (last,)).fetchone()[0])
PY
}

echo "== Package"
(cd "$package" && sha256sum -c --quiet SHA256SUMS) || block "the package does not match SHA256SUMS"

echo "== Git repositories"
while IFS= read -r -d '' git_dir; do
  check_repo "$(dirname "$git_dir")"
done < <(find "$HOME" -maxdepth 7 \( -name node_modules -o -path "$HOME/.cache" -o -path "$HOME/.claude/plugins" -o -path '*/.claude/worktrees' \) -prune -o -type d -name .git -print0 2>/dev/null)

echo "== Guild database"
if [ -f "$data_home/guild/guild.db" ]; then
  if ! late=$(late_events); then
    block "cannot compare guild.db with the package"
  elif [ "$late" -gt 0 ]; then
    block "$late guild events are newer than the package"
  fi
fi

echo "== Claude memory"
while IFS= read -r -d '' memory; do
  [ -n "$(ls -A "$memory")" ] || continue
  project=$(basename "$(dirname "$memory")")
  diff -rq "$memory" "$package/claude-memory/$project" > /dev/null 2>&1 || block "memory of $project is not in the package or changed"
done < <(find "$HOME/.claude/projects" -mindepth 2 -maxdepth 2 -type d -name memory -print0 2>/dev/null)

echo "== By hand"
review "Desktop, Documents, Downloads, guild-outputs and ~/.claude/plans"
review "sessions and solo players still running, user timers and crontab"
review "credentials: revoke or recreate them, never copy them"
review "Docker volumes and Claude transcripts: lost unless copied"

echo
if [ "$blocking" -gt 0 ]; then
  echo "$blocking blocking: do not wipe this computer"
  exit 1
fi
echo "nothing blocking: wipe only after the items to review by hand are closed"
