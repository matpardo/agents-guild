import json
import os
import re
import secrets
import shlex
import shutil
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from guild import (
    compact,
    config,
    localbase,
    migrate_files,
    migrate_report,
    migrate_repos,
    migrate_state,
    outputs,
    paths,
    sanitize,
    session_info,
    solo_players,
    timeutil,
)
from guild.commands import memory as memory_commands
from guild.commands import migrate_common
from guild.commands import solo as solo_commands
from guild.errors import GuildError

_STATE_NAME = "state.json"
_STATE_FOLDER = "project-state"
_OUTPUTS_FOLDER = "outputs"
_SCANNED = (_STATE_NAME, "handoffs", "memory", "claude-memory", "config", _STATE_FOLDER, _OUTPUTS_FOLDER)
_MAX_PACKERS = 4
_COPIES_WHILE_PACKING = 2
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")


def export(ctx, folder, allow_live):
    with migrate_common.exclusive(ctx):
        return _export(ctx, folder, allow_live)


def _export(ctx, folder, allow_live):
    projects = config.load_all_projects(ctx.projects_dir)
    clones = _clones(projects)
    destination = _destination(ctx, folder, clones)
    live = _live_sessions(ctx)
    if live and not allow_live:
        raise GuildError(
            "other sessions are live: {}; run `guild handoff` there and close them, or pass --allow-live".format(
                ", ".join(live)
            ),
            1,
        )
    try:
        sources = _state_sources(projects, destination)
        _require_space(destination, clones, sources)
        staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.new-", dir=destination.parent))
        try:
            state, hits, size = _write_package(ctx, staging, projects, clones, sources, live)
            leftover = _swap(staging, destination)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    except (OSError, sqlite3.Error) as error:
        raise GuildError(f"export failed, nothing was replaced: {error}", 1) from error
    return _summary(destination, state, hits, size, leftover), 0 if state["complete"] else 1


def _clones(projects):
    clones = {}
    for project in projects:
        for clone in localbase.locate_clones(project):
            clones.setdefault(os.path.realpath(clone["path"]), clone)
    return list(clones.values())


def _protected_folders(clones):
    folders = [
        paths.data_dir(),
        paths.config_dir(),
        paths.state_dir(),
        outputs.base_dir(),
        Path.home() / ".claude",
        paths.claude_projects_dir(),
        paths.claude_sessions_dir(),
    ]
    for clone in clones:
        folders.append(clone["path"])
        folders.extend(tree["path"] for tree in localbase.worktrees(clone["path"]))
    return [Path(folder).resolve() for folder in folders]


def _destination(ctx, folder, clones):
    destination = (Path(ctx.cwd) / Path(folder).expanduser()).resolve()
    for protected in _protected_folders(clones):
        if destination.is_relative_to(protected) or protected.is_relative_to(destination):
            raise GuildError(f"cannot export to {destination}: it is inside or holds {protected}", 1)
    if not destination.parent.is_dir():
        raise GuildError(f"cannot export to {destination}: {destination.parent} is not a folder", 1)
    if not destination.exists():
        return destination
    if _is_package(destination):
        _refuse_changed(destination)
        return destination
    if destination.is_dir() and not any(destination.iterdir()):
        return destination
    raise GuildError(f"{destination} exists and is not a migration package: choose another folder", 1)


def _state_sources(projects, destination):
    guild_folders = [paths.data_dir().resolve(), paths.config_dir().resolve(), destination]
    sources = {}
    for project in projects:
        sources[project["name"]] = [
            Path(os.path.realpath(os.path.expanduser(value))) for value in project.get("state_paths", [])
        ]
        for source in sources[project["name"]]:
            for folder in guild_folders:
                if source.is_relative_to(folder) or folder.is_relative_to(source):
                    raise GuildError(f"cannot export: state path {source} is inside or holds {folder}", 1)
    return sources


def _refuse_changed(package):
    changed = migrate_files.changed_since_sums(package)
    if changed:
        names = sanitize.collapse_to_single_line(", ".join(changed[:3]))
        raise GuildError(
            f"{package} holds {len(changed)} files added or edited after it was made ({names}): move them out first", 1
        )


def _is_package(folder):
    try:
        state = json.loads((folder / _STATE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(state, dict) and state.get("format") == migrate_state.FORMAT


def _live_sessions(ctx):
    live = session_info.live_session_ids(ctx.sessions_dir) - {ctx.session_id}
    return sorted(_session_label(ctx, session_id) for session_id in live)


def _session_label(ctx, session_id):
    party = ctx.conn.execute(
        "SELECT name FROM parties WHERE leader_session_id = ? AND state != 'closed'", (session_id,)
    ).fetchone()
    if party is not None:
        return f"party {party['name']}"
    adventurer = ctx.conn.execute(
        "SELECT id, job FROM adventurers WHERE session_id = ? AND state = 'active'", (session_id,)
    ).fetchone()
    if adventurer is not None:
        return sanitize.collapse_to_single_line(f"adventurer {adventurer['id']} ({adventurer['job']})")
    name = session_info.read_session_name(ctx.sessions_dir, session_id) or session_id
    return sanitize.collapse_to_single_line(sanitize.strip_control_sequences(f"session {name}"))


def _size_of(folder):
    return sum(os.lstat(os.path.join(root, name)).st_size for root, _, names in os.walk(folder) for name in names)


def _objects_size(clone):
    return _size_of(Path(clone["path"]) / ".git" / "objects")


def _state_size(source):
    if source.is_file():
        return source.stat().st_size
    return _size_of(source)


def _require_space(destination, clones, sources):
    needed = _COPIES_WHILE_PACKING * sum(_objects_size(clone) for clone in clones)
    needed += sum(_state_size(source) for found in sources.values() for source in found)
    needed += _size_of(outputs.base_dir().resolve())
    free = shutil.disk_usage(destination.parent).free
    if needed > free:
        raise GuildError(
            f"not enough space in {destination.parent}: packing needs up to {needed} bytes, {free} are free", 1
        )


def _bundle_names(clones):
    taken = set()
    names = []
    for clone in clones:
        base = _UNSAFE_NAME.sub("-", clone["repo"])
        name, number = base, 1
        while name.casefold() in taken:
            number += 1
            name = f"{base}-{number}"
        taken.add(name.casefold())
        names.append(f"bundles/{name}.bundle")
    return names


def _pack(staging, clone, name):
    entry = {
        "repo": clone["repo"],
        "path": clone["path"],
        "bundle": None,
        "size": 0,
        "refs": [],
        "left_out": {},
        "warnings": [],
        "error": None,
    }
    try:
        packed = migrate_repos.pack_repo(clone["path"], staging / name)
    except (GuildError, OSError) as error:
        return {**entry, "error": str(getattr(error, "message", error))}
    if packed.bundle is not None:
        entry.update(bundle=name, size=packed.bundle.stat().st_size)
    entry.update(refs=packed.refs, left_out=packed.left_out, warnings=packed.warnings)
    return entry


def _pack_all(staging, clones):
    (staging / "bundles").mkdir()
    with ThreadPoolExecutor(max_workers=min(_MAX_PACKERS, os.cpu_count())) as pool:
        return list(pool.map(lambda clone, name: _pack(staging, clone, name), clones, _bundle_names(clones)))


def _memory_of(party):
    return list(reversed(memory_commands.list_items(party)))


def _read_database(ctx, staging, clones):
    ctx.conn.execute("BEGIN")
    try:
        state = migrate_state.read(ctx.conn, clones, _memory_of)
        compact.copy_database(ctx.conn, staging / "guild.db")
    finally:
        ctx.conn.execute("COMMIT")
    return state


def _claude_memories(skipped):
    projects_dir = paths.claude_projects_dir()
    if not projects_dir.is_dir():
        return []
    memories = []
    for project in sorted(projects_dir.iterdir()):
        memory = project / "memory"
        if project.is_symlink() or memory.is_symlink():
            if memory.is_dir():
                skipped.append(f"symbolic link: {memory}")
            continue
        if memory.is_dir() and any(memory.iterdir()):
            memories.append((project.name, memory))
    return memories


def _copy_files(staging):
    copied = migrate_files.Copied()
    migrate_files.copy_tree(paths.handoffs_dir(), staging / "handoffs", migrate_files.is_secret, copied)
    migrate_files.copy_tree(paths.memory_dir(), staging / "memory", migrate_files.is_secret, copied)
    migrate_files.copy_tree(paths.config_dir(), staging / "config", migrate_files.is_config_secret, copied)
    (staging / "claude-memory").mkdir()
    for project, memory in _claude_memories(copied.skipped):
        migrate_files.copy_tree(memory, staging / "claude-memory" / project, migrate_files.is_secret, copied)
    return copied


def _copy_state_path(staging, source, name, copied):
    entry = {"path": str(source), "copy": None, "exists": source.exists()}
    if not entry["exists"]:
        return entry
    if not source.is_file() and not source.is_dir():
        copied.skipped.append(f"not a regular file: {source}")
        return entry
    if migrate_files.is_secret(Path(source.name)):
        copied.left_out.append(str(source))
        return entry
    migrate_files.copy_tree(source, staging / name, migrate_files.is_secret, copied)
    return {**entry, "copy": name}


def _copy_state(staging, sources, copied):
    return {
        project: [
            _copy_state_path(staging, source, f"{_STATE_FOLDER}/{project}/{number}/{source.name}", copied)
            for number, source in enumerate(found, start=1)
        ]
        for project, found in sources.items()
    }


def _solo_rows(ctx, projects):
    projects_by_name = {project["name"]: project for project in projects}
    live = session_info.live_session_ids(ctx.sessions_dir)
    return [
        {
            "project": row["project"],
            "repo": row["repo"],
            "job": row["job"],
            "state": row["state"],
            "paused": solo_players.is_paused(ctx.conn, row["health_job"]),
            "line": solo_commands.format_row(row).strip(),
        }
        for row in solo_players.models(ctx.conn, ctx.now, projects_by_name, live)
    ]


def _project_entries(projects, bundles, state_copies):
    located = {bundle["path"]: bundle["bundle"] for bundle in bundles}
    return [
        {
            "name": project["name"],
            "repos": project["github"]["repos"],
            "lifecycle": project.get("lifecycle", {}),
            "health_jobs": project.get("health_jobs", []),
            "state_paths": state_copies[project["name"]],
            "clones": [
                {"repo": clone["repo"], "path": clone["path"], "bundle": located.get(clone["path"])}
                for clone in localbase.locate_clones(project)
            ],
        }
        for project in projects
    ]


def _warnings(staging, projects, bundles, state_copies, players, copied, live):
    warnings = []
    if staging.stat().st_mode & 0o077:
        warnings.append("this drive does not keep private permissions: anyone who reads it reads the package")
    cloned = {bundle["repo"] for bundle in bundles}
    warnings.extend(
        f"no clone found for {repo}: it is not packed"
        for project in projects
        for repo in project["github"]["repos"]
        if repo not in cloned
    )
    for bundle in bundles:
        if bundle["error"] is not None:
            warnings.append(f"{bundle['path']} was NOT packed: {bundle['error']}")
        warnings.extend(bundle["warnings"])
    warnings.extend(f"not copied, {skipped}" for skipped in copied.skipped)
    warnings.extend(
        f"state path of {project} does not exist: {entry['path']}"
        for project, entries in state_copies.items()
        for entry in entries
        if not entry["exists"]
    )
    warnings.extend(
        f"solo player {player['job']} on {player['repo']} is not paused: stop it before using the new computer"
        for player in players
        if not player["paused"]
    )
    warnings.extend(f"live during the export: {session}" for session in live)
    return warnings


def _write_package(ctx, staging, projects, clones, sources, live):
    bundles = _pack_all(staging, clones)
    database = _read_database(ctx, staging, clones)
    copied = _copy_files(staging)
    state_copies = _copy_state(staging, sources, copied)
    made_for_person = _copy_state_path(staging, outputs.base_dir().resolve(), _OUTPUTS_FOLDER, copied)
    players = _solo_rows(ctx, projects)
    state = {
        "format": migrate_state.FORMAT,
        "created_at": timeutil.to_iso(ctx.now),
        "origin": ctx.origin,
        "home": str(Path.home()),
        "complete": all(bundle["error"] is None for bundle in bundles),
        "projects": _project_entries(projects, bundles, state_copies),
        "bundles": bundles,
        "outputs": made_for_person,
        "solo_players": players,
        "live_sessions": live,
        "files_left_out": copied.left_out,
        "warnings": _warnings(staging, projects, bundles, state_copies, players, copied, live),
        **database,
    }
    (staging / _STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    hits = migrate_files.secret_hits(staging, _SCANNED)
    report = migrate_report.render(state, hits, len(migrate_files.files_in(staging / _OUTPUTS_FOLDER)))
    (staging / "REPORT.md").write_text(report, encoding="utf-8", errors="replace")
    (staging / "START-HERE.md").write_text(migrate_report.START_HERE, encoding="utf-8")
    migrate_files.write_sums(staging)
    return state, hits, _size_of(staging)


def _swap(staging, destination):
    os.sync()
    if not destination.exists():
        os.rename(staging, destination)
        return None
    previous = destination.parent / f".{destination.name}.old-{secrets.token_hex(4)}"
    os.rename(destination, previous)
    try:
        os.rename(staging, destination)
    except BaseException:
        os.rename(previous, destination)
        raise
    shutil.rmtree(previous, ignore_errors=True)
    return previous if previous.exists() else None


def _summary(destination, state, hits, size, leftover):
    counted = ("parties", "quests", "prs", "asks", "ideas", "adventurers", "dungeons")
    packed = sum(1 for bundle in state["bundles"] if bundle["error"] is None)
    failed = len(state["bundles"]) - packed
    complete = "yes" if state["complete"] else f"NO, {failed} repositories were not packed"
    lines = [
        f"package: {destination} ({size} bytes)",
        "moved: {}, {} repositories".format(", ".join(f"{len(state[key])} {key}" for key in counted), packed),
        f"warnings: {len(state['warnings'])} (see REPORT.md)",
        f"possible secrets: {len(hits)} (see REPORT.md)",
        f"complete: {complete}",
        f"next: run ./check-move.sh {shlex.quote(str(destination))} from the guild clone",
        "keep it on an encrypted drive: it holds source code and private records",
    ]
    if leftover is not None:
        lines.append(f"the earlier package could not be deleted, delete it by hand: {leftover}")
    return sanitize.strip_control_sequences("\n".join(lines))
