#!/usr/bin/env bash
set -uo pipefail

if [ $# -ne 1 ] || [ ! -f "$1/SHA256SUMS" ]; then
  echo "usage: $0 <package folder with SHA256SUMS>" >&2
  exit 2
fi
package=$(cd "$1" && pwd)
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
blocking=0
housekeeping=(
  cost.sampled resources.sampled epic.synced tracker.synced pr.synced dependabot.synced main.status_synced
  dependabot.announced handoff.pruned db.compacted lifecycle.ran leader.located leader.window_launched
  leader.window_recorded health_window.launched session.waiting session.stopped session.working
  solo.launched solo.paused solo.resumed notice.seen notice.unseen pr.comments_acknowledged
)
caches=(node_modules .venv venv __pycache__ .pytest_cache .ruff_cache .mypy_cache .tox .next .turbo .parcel-cache .gradle '*.pyc' .DS_Store)

block() { blocking=$((blocking + 1)); echo "  BLOCK  $*"; }
review() { echo "  REVIEW $*"; }

scratch=$(mktemp -d) || exit 2
trap 'rm -rf "$scratch"' EXIT

packaged_commits="" snapshots="" snapshot_bundles=()
for bundle in "$package"/bundles/*.bundle; do
  [ -f "$bundle" ] || continue
  heads=$(git bundle list-heads "$bundle")
  packaged_commits+=$(cut -d' ' -f1 <<< "$heads")$'\n'
  dirty=$(sed -n 's|^\([0-9a-f]*\) refs/packed/dirty/.*|\1|p' <<< "$heads")
  [ -n "$dirty" ] || continue
  snapshots+=$dirty$'\n'
  snapshot_bundles+=("$bundle")
done

stash_is_packaged() {
  local repo=$1 entry=$2 patch content
  content=$(git -C "$repo" stash show -p --binary "$entry" | sha256sum)
  for patch in "$package"/patches/*.patch; do
    [ -f "$patch" ] && [ "$(sha256sum < "$patch")" = "$content" ] && return 0
  done
  return 1
}

is_cache() {
  local path=$1 cache
  for cache in "${caches[@]}"; do
    [[ /$path/ == */$cache/* ]] && return 0
  done
  return 1
}

quoted() {
  local value=${1//\\/\\\\}
  value=${value//\"/\\\"}
  printf '"%s"' "${value//$'\n'/\\n}"
}

encoded() {
  local value=${1//\%/%25}
  printf '%s' "${value//$'\n'/%0A}"
}

decoded() {
  local value=${1//%0A/$'\n'}
  printf '%s' "${value//\%25/%}"
}

open_store() {
  local repo=$1 format bundle
  format=$(git -C "$repo" rev-parse --show-object-format) || return 1
  source_objects=$(quoted "$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)/objects")
  store=$(mktemp -d "$scratch/XXXXXX") || return 1
  git init -q --bare --template= --object-format="$format" "$store" || return 1
  printf '%s\n' "$source_objects" > "$store/objects/info/alternates"
  for bundle in "${snapshot_bundles[@]}"; do
    git -C "$store" bundle unbundle "$bundle" > /dev/null 2>&1
  done
}

in_store() {
  GIT_INDEX_FILE="$store/index" GIT_OBJECT_DIRECTORY="$store/objects" GIT_ALTERNATE_OBJECT_DIRECTORIES="$source_objects" \
    git -c core.fsmonitor=false -c core.hooksPath=/dev/null -c core.splitIndex=false -c core.safecrlf=false \
    -c filter.lfs.clean= -c filter.lfs.smudge= -c filter.lfs.process= -c filter.lfs.required=false -C "$worktree" "$@"
}

is_checked_on_its_own() {
  local directory=$1
  git -C "$repo" worktree list --porcelain -z | grep -zxF "worktree $directory" > /dev/null && return 0
  [[ -d $directory/.git && $directory/ != */.claude/worktrees/* ]]
}

snapshot_is_current() {
  local index path label snapshot message parent tree left_out excluded=() pathspecs=()
  changed_since=""
  [ ${#snapshot_bundles[@]} -gt 0 ] || return 1
  git -C "$worktree" status --porcelain=v2 --ignore-submodules=none | grep '^[12u] .. S' > /dev/null && return 1
  while IFS= read -r -d '' path; do
    [[ $path == */ ]] || continue
    is_checked_on_its_own "$worktree/${path%/}" || return 1
    excluded+=(":(exclude,literal)${path%/}")
  done < <(git -C "$worktree" ls-files -z --others --exclude-standard)
  [ ${#excluded[@]} -eq 0 ] || pathspecs=(-- . "${excluded[@]}")
  if [ -z "$store" ]; then
    open_store "$repo" || return 1
  fi
  index=$(git -C "$worktree" rev-parse --path-format=absolute --git-path index)
  rm -f "$store/index" "$store/full-index"
  [ ! -f "$index" ] || cp -p "$index" "$store/index"
  in_store add -A "${pathspecs[@]}" > /dev/null 2>&1 || return 1
  cp -p "$store/index" "$store/full-index"
  if [ "$worktree" = "$main_worktree" ]; then
    label=.
  else
    label=$(encoded "${worktree#"$main_worktree"/}")
  fi
  for snapshot in $snapshots; do
    message=$(git -C "$store" log -1 --no-show-signature --format=%B "$snapshot" 2> /dev/null) || continue
    grep -qxF "worktree: $label" <<< "$message" || continue
    parent=$(git -C "$store" rev-parse -q --verify "$snapshot^")
    [ -z "$parent" ] || git -C "$repo" cat-file -e "$parent" 2> /dev/null || continue
    cp -p "$store/full-index" "$store/index"
    left_out=()
    while IFS= read -r path; do
      left_out+=("$(decoded "$path")")
    done < <(sed -n 's/^left-out: //p' <<< "$message")
    [ ${#left_out[@]} -eq 0 ] || printf '%s\0' "${left_out[@]}" | in_store update-index --force-remove -z --stdin
    tree=$(in_store write-tree) || continue
    if [ "$tree" = "$(git -C "$store" rev-parse "$snapshot^{tree}")" ]; then
      for path in "${left_out[@]}"; do
        review "$worktree/$path is NOT in the package: it looks like a credential"
      done
      return 0
    fi
    changed_since=$(in_store diff-tree -r --no-renames --name-only "$snapshot" "$tree" | head -n 3 | paste -sd, | sed 's/,/, /g')
  done
  return 1
}

check_worktree() {
  local worktree=$1 status line path changed=0 changed_since
  if ! status=$(git -c core.quotePath=false -C "$worktree" status --porcelain --untracked-files=normal --ignored=matching); then
    block "cannot read the status of $worktree"
    return
  fi
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    if [[ $line != '!! '* ]]; then
      changed=$((changed + 1))
      continue
    fi
    path=${line:3}
    path=${path#\"}
    path=${path%\"}
    path=${path%/}
    is_cache "$path" && continue
    if [[ ${path##*/} == .env* ]]; then
      env_files+=("$path")
    else
      review "ignored: $worktree/$path"
    fi
  done <<< "$status"
  [ "$changed" -gt 0 ] || return 0
  snapshot_is_current && return
  block "$changed uncommitted or untracked files in $worktree${changed_since:+: changed after the package was made: $changed_since}"
}

check_repo() {
  local repo=$1 known=() env_files=() commit pending refs remote remotes tips published="" worktree entry main_worktree="" store="" source_objects=""
  echo "- $repo"
  remotes=$(git -C "$repo" remote)
  [ -n "$remotes" ] || review "$repo has no remote: the package is its only other copy"
  while read -r remote; do
    [ -n "$remote" ] || continue
    if GIT_TERMINAL_PROMPT=0 timeout 60 git -C "$repo" fetch --quiet --no-prune --no-tags --no-auto-gc \
      --no-recurse-submodules --no-write-fetch-head --refmap= "$remote" "+refs/heads/*:refs/remotes/$remote/*" < /dev/null \
      && tips=$(GIT_TERMINAL_PROMPT=0 timeout 60 git -C "$repo" ls-remote --heads "$remote" < /dev/null); then
      published+=$(cut -f1 <<< "$tips")$'\n'
    else
      review "$remote of $repo could not be refreshed: its branches are not counted as safe"
    fi
  done <<< "$remotes"
  while read -r commit; do
    [ -n "$commit" ] && git -C "$repo" cat-file -e "$commit^{commit}" 2>/dev/null && known+=("$commit")
  done <<< "$published$packaged_commits"
  if ! pending=$(git -C "$repo" log --no-show-signature --format=%S --exclude=refs/stash --all --not "${known[@]}"); then
    block "cannot read the history of $repo"
    return
  fi
  if [ -n "$pending" ]; then
    refs=$(sort <<< "$pending" | uniq -c | awk '{ printf "%s%s %s", separator, $2, $1; separator = ", " }')
    block "$(wc -l <<< "$pending") commits are neither on a remote nor in the package: $refs"
  fi
  while IFS= read -r -d '' worktree; do
    main_worktree=${main_worktree:-$worktree}
    [ -d "$worktree" ] || continue
    check_worktree "$worktree"
  done < <(git -C "$repo" worktree list --porcelain -z | sed -zn 's/^worktree //p')
  while read -r entry commit; do
    [ -n "$entry" ] || continue
    grep -qxF "$commit" <<< "$packaged_commits" && continue
    stash_is_packaged "$repo" "$entry" || block "$entry is not in the package"
    git -C "$repo" rev-parse -q --verify "$entry^3" > /dev/null && block "$entry also holds untracked files"
  done < <(git -C "$repo" stash list --format='%gd %H')
  if [ ${#env_files[@]} -gt 0 ]; then
    review "${#env_files[@]} ignored .env files in $repo: $(printf '%s\n' "${env_files[@]}" | LC_ALL=C sort -u | paste -sd, | sed 's/,/, /g')"
  fi
}

late_events() {
  python3 -I - "$data_home/guild/guild.db" "$package/guild.db" "${housekeeping[@]}" <<'PY'
import sqlite3
import sys

live = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
copied = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro&immutable=1", uri=True)
last = copied.execute("select coalesce(max(seq), 0) from events").fetchone()[0]
ignored = sys.argv[3:]
query = (
    f"select kind, count(*) from events where seq > ? and kind not in ({','.join('?' * len(ignored))})"
    " group by kind order by min(seq)"
)
late = live.execute(query, (last, *ignored)).fetchall()
if late:
    kinds = ", ".join(f"{kind} {count}" for kind, count in late)
    print(f"{sum(count for _, count in late)} guild events are newer than the package: {kinds}")
PY
}

echo "== Package"
(cd "$package" && sha256sum -c --quiet SHA256SUMS) || block "the package does not match SHA256SUMS"

echo "== Git repositories"
echo "  not searched: node_modules, ~/.cache, ~/.claude/plugins and .claude/worktrees folders"
echo "  ignored caches not listed: ${caches[*]}"
while IFS= read -r -d '' git_dir; do
  check_repo "$(dirname "$git_dir")"
done < <(find "$HOME" \( -name node_modules -o -path "$HOME/.cache" -o -path "$HOME/.claude/plugins" -o -path '*/.claude/worktrees' \) -prune -o -type d -name .git -prune -print0)

echo "== Guild database"
if [ -f "$data_home/guild/guild.db" ]; then
  if ! late=$(late_events); then
    block "cannot compare guild.db with the package"
  elif [ -n "$late" ]; then
    block "$late"
  fi
fi

echo "== Claude memory"
while IFS= read -r -d '' memory; do
  [ -n "$(ls -A "$memory")" ] || continue
  project=$(basename "$(dirname "$memory")")
  diff -rq "$memory" "$package/claude-memory/$project" > /dev/null 2>&1 || block "memory of $project is not in the package or changed"
done < <(find "$HOME/.claude/projects" -mindepth 2 -maxdepth 2 -type d -name memory -print0 2>/dev/null)

echo "== By hand"
review "everything in $HOME, largest first:"
find "$HOME" -mindepth 1 -maxdepth 1 -print0 | du -sh --files0-from=- | sort -rh | sed 's/^/    /'
for name in .ssh .gnupg .local/share/keyrings .mozilla .config/google-chrome .config/chromium .config/BraveSoftware \
  .config/microsoft-edge snap/firefox .var/app .local/share/Trash .claude/plans .claude/skills .claude/agents \
  .config/systemd/user guild-outputs; do
  if [ -e "$HOME/$name" ]; then
    review "$(du -shD "$HOME/$name" | cut -f1) ~/$name"
  fi
done
if command -v lsblk > /dev/null; then
  review "other disks are not checked:"
  lsblk -e7 -o NAME,SIZE,FSTYPE,MOUNTPOINTS | sed 's/^/    /'
fi
review "sessions and solo players still running (confirm with guild solo list), user timers and crontab"
review "credentials: revoke or recreate them, never copy them"
review "Docker volumes and Claude transcripts: lost unless copied"

echo
if [ "$blocking" -gt 0 ]; then
  echo "$blocking blocking: do not wipe this computer"
  exit 1
fi
echo "nothing blocking: wipe only after the items to review by hand are closed"
