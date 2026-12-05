import fnmatch
import os
import subprocess
from pathlib import Path

from guild import (
    config,
    identity,
    raid_members,
    timeutil,
)
from guild.commands import claim as claim_commands

_EDIT_TOOL_PATH_FIELDS = {
    "Edit": "file_path",
    "Write": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}


def _edit_file_path(tool_name, tool_input):
    field = _EDIT_TOOL_PATH_FIELDS.get(tool_name)
    if field is None:
        return None
    return tool_input.get(field) or None


def _first_existing_ancestor(path):
    current = path.parent
    while not current.exists():
        parent = current.parent
        if parent == current:
            return current
        current = parent
    return current


def _git_toplevel(file_path):
    start_dir = _first_existing_ancestor(Path(file_path))
    try:
        result = subprocess.run(
            ["git", "-C", str(start_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _relative_posix_path(file_path, toplevel):
    return os.path.relpath(str(file_path), toplevel).replace(os.sep, "/")


def _matching_shared_area(relative_path, shared_areas):
    for pattern in shared_areas:
        if fnmatch.fnmatch(relative_path, pattern):
            return pattern
    return None


def _shared_area_deny_reason(ctx, binding, holder_party, holder_expires_at, matched_glob):
    local_time = timeutil.from_iso(holder_expires_at).astimezone().strftime("%H:%M")
    caller_raids = raid_members.member_raid_names(ctx.conn, ctx.now, binding["party"])
    holder_raids = raid_members.member_raid_names(ctx.conn, ctx.now, holder_party)
    shared_raids = set(caller_raids) & set(holder_raids)
    if shared_raids:
        raid_name = sorted(shared_raids)[0]
        coordination = "coordinate in the raid (guild notice --to raid:{}) or wait".format(raid_name)
    else:
        coordination = "coordinate with party '{}' or wait".format(holder_party)
    return "guild: '{}' is claimed by party '{}' until {} — {}".format(
        matched_glob, holder_party, local_time, coordination
    )


def _foreign_holder_reason(ctx, binding, project, matched_glob):
    row = ctx.conn.execute(
        "SELECT party, expires_at FROM claims WHERE project = ? AND area = ?",
        (project, "area:{}".format(matched_glob)),
    ).fetchone()
    if row is None or timeutil.is_expired(ctx.now, row["expires_at"]) or row["party"] == binding["party"]:
        return None
    return _shared_area_deny_reason(ctx, binding, row["party"], row["expires_at"], matched_glob)


def _claim_shared_area_or_deny(ctx, binding, project, project_data, matched_glob, agent_type):
    reason = _foreign_holder_reason(ctx, binding, project, matched_glob)
    if reason is not None:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    claim_commands.claim(ctx, "area:{}".format(matched_glob), project_data["shared_area_claim_ttl"], agent_type)
    return None


def pre_edit(ctx, tool_name, tool_input, agent_type):
    file_path = _edit_file_path(tool_name, tool_input)
    if file_path is None:
        return None
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is None:
        return None
    project = config.resolve_project(ctx.cwd, config.load_all_projects(ctx.projects_dir))
    if project is None:
        return None
    project_data = config.load_project(ctx.projects_dir, project)
    shared_areas = project_data.get("shared_areas")
    if not shared_areas:
        return None
    toplevel = _git_toplevel(file_path)
    if toplevel is None:
        return None
    relative_path = _relative_posix_path(file_path, toplevel)
    matched_glob = _matching_shared_area(relative_path, shared_areas)
    if matched_glob is None:
        return None
    return _claim_shared_area_or_deny(ctx, binding, project, project_data, matched_glob, agent_type)


def staged_paths(cwd):
    result = subprocess.run(
        ["git", "-C", str(cwd), "diff", "--cached", "--name-only"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line]


def claim_shared_areas_or_reasons(ctx, paths):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is None:
        return []
    project = config.resolve_project(ctx.cwd, config.load_all_projects(ctx.projects_dir))
    if project is None:
        return []
    project_data = config.load_project(ctx.projects_dir, project)
    shared_areas = project_data.get("shared_areas")
    if not shared_areas:
        return []
    matched_globs = sorted({glob for glob in (_matching_shared_area(path, shared_areas) for path in paths) if glob})
    reasons = [
        reason
        for reason in (_foreign_holder_reason(ctx, binding, project, glob) for glob in matched_globs)
        if reason is not None
    ]
    if reasons:
        return reasons
    for glob in matched_globs:
        claim_commands.claim(ctx, "area:{}".format(glob), project_data["shared_area_claim_ttl"], None)
    return []


def pre_commit(ctx, paths_in_commit):
    return claim_shared_areas_or_reasons(ctx, paths_in_commit)
