import hashlib
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

from guild import (
    background,
    config,
    ctx_pressure,
    db,
    due_jobs,
    events,
    identity,
    names,
    paths,
    raid_members,
    resume,
    session_info,
    session_status,
    statusline_state,
    timeutil,
    tmux_windows,
    transcripts,
)
from guild.commands import adventurer as adventurer_commands
from guild.commands import brief as brief_commands
from guild.commands import inbox as inbox_commands
from guild.commands import memory as memory_commands
from guild.commands import next as next_commands
from guild.commands import party as party_commands
from guild.commands import task_brief
from guild.errors import GuildError
from guild.identity import UNBOUND_HINT

_IDLE_COMPACTION_SECONDS = 30 * 60


COMPACTION_INSTRUCTIONS = (
    "Compaction summary: keep only what is still in flight. Keep the current task ref, "
    "running subagents and background commands with their ids, waits, uncommitted or unpushed work, "
    "and open decisions with their ids. Drop exploration, file contents, tool output and finished steps. "
    "The session brief and memory are injected again after the compaction."
)


def _resume_marker_path(ctx, generation):
    return ctx.state_dir / "hints" / "resumed-{}-g{}".format(identity.cursor_key(ctx.session_id), generation)


def _touch_marker(marker):
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def _brief_or_failure(ctx, binding):
    try:
        return task_brief.render_for_binding(ctx, binding), []
    except Exception as error:
        return [], ["guild: task brief unavailable ({})".format(type(error).__name__)]


def _resume_lines(ctx, binding):
    if binding["generation"] <= 1:
        return []
    marker = _resume_marker_path(ctx, binding["generation"])
    if marker.exists():
        return []
    memory_lines = memory_commands.framed_memory(binding["party"])
    brief_lines, failure_lines = _brief_or_failure(ctx, binding)
    if brief_lines:
        _touch_marker(marker)
        lines = brief_lines + [""] + next_commands.run(ctx, binding, False, False)
        return lines + [""] + memory_lines if memory_lines else lines
    handoff_content = party_commands.previous_handoff_content(ctx.conn, binding["party"], binding["generation"])
    if handoff_content is None:
        return failure_lines
    _touch_marker(marker)
    lines = (
        party_commands.framed_handoff(handoff_content)
        + [""]
        + next_commands.run(ctx, binding, False, False)
        + failure_lines
    )
    return lines + [""] + memory_lines if memory_lines else lines


def _compact_context_lines(ctx, binding, source):
    if source != "compact":
        return []
    brief_lines, failure_lines = _brief_or_failure(ctx, binding)
    memory_lines = memory_commands.framed_memory(binding["party"])
    lines = brief_lines + failure_lines
    if brief_lines and memory_lines:
        lines = lines + [""]
    return lines + memory_lines


def _auto_resume_lines(ctx, resume_party, permission_mode):
    if resume_party is None:
        return []
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is not None and binding["party"] == resume_party:
        return []
    label = "GUILD_RESUME={} not applied".format(resume_party)
    try:
        names.validate_name(resume_party, "party name")
    except GuildError as error:
        return ["{}: {}".format(label, error.message)]
    row = ctx.conn.execute("SELECT state FROM parties WHERE name = ?", (resume_party,)).fetchone()
    if row is None:
        return ["{}: unknown party".format(label)]
    if row["state"] != "awaiting-leader":
        return ["{}: party is {}".format(label, row["state"])]
    return [party_commands.resume(ctx, resume_party, None, permission_mode).splitlines()[0]]


def _auto_adventurer_lines(ctx, health_job, source):
    if health_job is None or source != "startup":
        return []
    if identity.resolve_binding(ctx.conn, ctx.session_id) is not None:
        return []
    if identity.resolve_adventurer(ctx.conn, ctx.session_id) is not None:
        return []
    try:
        return [
            adventurer_commands.start(
                ctx, None, None, health_job, "health job {} launched by the human".format(health_job)
            )
        ]
    except GuildError as error:
        return ["GUILD_ADVENTURER_JOB={} not applied: {}".format(health_job, error.message)]


def _membership_warning_marker_path(ctx, raid_name, expires_at):
    digest = hashlib.sha256("{}|{}".format(raid_name, expires_at).encode()).hexdigest()[:16]
    return ctx.state_dir / "hints" / "raid-warn-{}-{}".format(identity.cursor_key(ctx.session_id), digest)


def _membership_warning_lines(ctx, binding):
    if binding is None:
        return []
    lines = []
    for row in raid_members.member_raids(ctx.conn, ctx.now, binding["party"]):
        if row["expires_at"] is None:
            continue
        remaining = timeutil.from_iso(row["expires_at"]) - ctx.now
        if remaining > timeutil.MEMBERSHIP_WARNING_WINDOW:
            continue
        marker = _membership_warning_marker_path(ctx, row["raid"], row["expires_at"])
        if marker.exists():
            continue
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        lines.append(
            "guild: raid {} membership expires in {}h"
            " — renew with guild raid join {} --ttl <dur> or --until-leave".format(
                row["raid"], timeutil.hours_until(ctx.now, row["expires_at"]), row["raid"]
            )
        )
    return lines


def _pause_marker_path(ctx, raid_name, paused_at):
    digest = hashlib.sha256("{}|{}".format(raid_name, paused_at).encode()).hexdigest()[:16]
    return ctx.state_dir / "hints" / "raid-pause-{}-{}".format(identity.cursor_key(ctx.session_id), digest)


def _pause_lines(ctx, binding):
    if binding is None:
        return []
    lines = []
    for row in raid_members.paused_member_raids(ctx.conn, ctx.now, binding["party"]):
        marker = _pause_marker_path(ctx, row["raid"], row["paused_at"])
        if marker.exists():
            continue
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        lines.append("raid {} paused: finish current step and leave guild handoff".format(row["raid"]))
    return lines


_NOTIFICATION_WAITS = {
    "permission_prompt": ("permission", "waiting-permission"),
    "elicitation_dialog": ("elicitation", "waiting-permission"),
    "idle_prompt": ("idle", "waiting-input"),
}


_LIMIT_ERRORS = ("rate_limit", "billing_error")


def _session_actor(ctx):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is not None:
        return binding
    adventurer = identity.resolve_adventurer(ctx.conn, ctx.session_id)
    if adventurer is None:
        return None
    return {"party": None, "project": adventurer["project"]}


def _mark_working(ctx, binding):
    if binding is None:
        return
    if not session_status.is_change(ctx.conn, ctx.session_id, "working"):
        return
    session_status.record_change(ctx, binding, "session.working", {})


def _spawn_due_jobs(ctx):
    due_jobs.spawn_due(ctx.state_dir, ctx.cwd, time.time(), due_jobs.spawn_detached)


def _record_stopped(ctx):
    binding = _session_actor(ctx)
    if binding is None:
        return
    with db.writing(ctx.conn):
        if not session_status.is_change(ctx.conn, ctx.session_id, "stopped"):
            return
        session_status.record_change(ctx, binding, "session.stopped", {})


def _finished_adventurer_window(ctx, tmux, tmux_pane):
    if tmux_pane is None or ctx.session_id is None:
        return None
    latest = ctx.conn.execute(
        "SELECT state FROM adventurers WHERE session_id = ? ORDER BY id DESC LIMIT 1", (ctx.session_id,)
    ).fetchone()
    if latest is None or latest["state"] != "done":
        return None
    if not tmux.installed():
        return None
    window_id = tmux_windows.window_id_of_pane(tmux, tmux_pane)
    if window_id is None:
        return None
    if ctx.conn.execute("SELECT 1 FROM health_windows WHERE window_id = ?", (window_id,)).fetchone() is None:
        return None
    if not tmux_windows.window_in_session(tmux, window_id):
        return None
    return tmux_pane


def stop(ctx, tmux, tmux_pane):
    _spawn_due_jobs(ctx)
    _record_stopped(ctx)
    pane = _finished_adventurer_window(ctx, tmux, tmux_pane)
    if pane is None:
        return
    tmux_windows.kill_pane(tmux, pane)


def _subagent_meta_path(transcript_path, agent_id):
    if not transcript_path:
        return ""
    return str(
        Path(transcript_path).with_suffix("") / "subagents" / "agent-{}.meta.json".format(names.safe_key(agent_id))
    )


def subagent_start(ctx, agent_id, transcript_path):
    if agent_id is None or _session_actor(ctx) is None:
        return
    meta_path = _subagent_meta_path(transcript_path, agent_id)
    background.mark(ctx.state_dir, ctx.session_id, background.subagent_key(agent_id), meta_path)


def subagent_stop(ctx, agent_id, agent_transcript_path):
    if agent_id is None or _session_actor(ctx) is None:
        return
    key = background.subagent_key(agent_id)
    if transcripts.pending_background_ids(agent_transcript_path):
        background.mark(ctx.state_dir, ctx.session_id, key, background.WAITING_ON_OWN_WORK)
        return
    background.clear(ctx.state_dir, ctx.session_id, key)


_BLOCKING_WAITS = ("permission", "elicitation")


def _hides_pending_permission(wait, previous_row):
    return wait == "idle" and previous_row is not None and previous_row["status"] == "waiting-permission"


def _run_push(ctx, binding, wait, push_runner):
    if binding["project"] is None or binding["party"] is None:
        return
    notify_config = config.load_project(ctx.projects_dir, binding["project"]).get("notify")
    if notify_config is None:
        return
    try:
        push_runner(notify_config["command"] + [binding["party"], wait])
    except OSError as error:
        sys.stderr.write("guild: notify command failed: {}\n".format(error))


def notification(ctx, notification_type, message, push_runner):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is None:
        return
    mapped = _NOTIFICATION_WAITS.get(notification_type)
    if mapped is None:
        return
    wait, status = mapped
    with db.writing(ctx.conn):
        previous_row = session_status.current(ctx.conn, ctx.session_id)
        if _hides_pending_permission(wait, previous_row):
            return
        if not session_status.is_change(ctx.conn, ctx.session_id, status):
            return
        session_status.record_change(ctx, binding, "session.waiting", session_status.waiting_payload(wait, message))
    if wait not in _BLOCKING_WAITS:
        return
    _run_push(ctx, binding, wait, push_runner)


def stop_failure(ctx, error, push_runner):
    _spawn_due_jobs(ctx)
    if error not in _LIMIT_ERRORS:
        _record_stopped(ctx)
        return
    actor = _session_actor(ctx)
    if actor is None:
        return
    with db.writing(ctx.conn):
        if not session_status.is_change(ctx.conn, ctx.session_id, "waiting-limit"):
            return
        session_status.record_change(ctx, actor, "session.waiting", session_status.waiting_payload("limit", error))
    _run_push(ctx, actor, "limit", push_runner)


def _adopt_tmux_window(ctx, binding, tmux, tmux_pane):
    if tmux_pane is None:
        return
    if tmux_windows.recorded_window(ctx.conn, binding["party"], binding["generation"]) is not None:
        return
    window_id = tmux_windows.window_id_of_pane(tmux, tmux_pane)
    if window_id is None or not tmux_windows.window_in_session(tmux, window_id):
        return
    with db.writing(ctx.conn):
        events.record(
            ctx.conn,
            ctx.now,
            ctx.origin,
            binding["party"],
            ctx.session_id,
            binding["project"],
            "leader.window_recorded",
            "local",
            {"party": binding["party"], "generation": binding["generation"], "window_id": window_id},
        )


def session_start(ctx, resume_party, health_job, permission_mode, source, tmux, tmux_pane):
    if source in ("startup", "resume") and ctx.session_id is not None:
        background.clear_subagents(ctx.state_dir, ctx.session_id)
    lines = _auto_resume_lines(ctx, resume_party, permission_mode)
    lines.extend(_auto_adventurer_lines(ctx, health_job, source))
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is not None:
        party_commands.locate_if_changed(ctx, binding, permission_mode)
        _adopt_tmux_window(ctx, binding, tmux, tmux_pane)
        lines.extend(_resume_lines(ctx, binding))
        lines.extend(_compact_context_lines(ctx, binding, source))
        with db.writing(ctx.conn):
            _mark_working(ctx, binding)
        lines.extend(_compact_nudge_lines(ctx, binding, source, tmux))
    lines.extend(brief_commands.render_brief(ctx))
    lines.extend(_membership_warning_lines(ctx, binding))
    _spawn_due_jobs(ctx)
    return "\n".join(lines)


def _hint_marker_path(ctx):
    return ctx.state_dir / "hints" / identity.cursor_key(ctx.session_id)


def _nudge_marker_path(ctx):
    return ctx.state_dir / "hints" / "nudge-{}".format(identity.cursor_key(ctx.session_id))


def _ctx_nudge_lines(ctx, binding, tmux):
    if binding is None or binding["project"] is None:
        return []
    project = binding["project"]
    project_data = config.load_project(ctx.projects_dir, project)
    global_config = config.load_global(paths.global_config_path())
    pressure = ctx_pressure.reading(ctx.state_dir, ctx.session_id, global_config, project_data)
    if pressure is None or not pressure["high"]:
        return []
    marker = _nudge_marker_path(ctx)
    if marker.exists():
        return []
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return [_nudge_text(ctx, binding, "Context at {}%".format(pressure["pct"]), tmux)]


def _compact_nudge_lines(ctx, binding, source, tmux):
    if source != "compact" or binding["project"] is None:
        return []
    marker = _nudge_marker_path(ctx)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return [_nudge_text(ctx, binding, "Context was compacted", tmux)]


def _idle_compaction(ctx):
    silence = ctx.now.timestamp() - statusline_state.ctx_recorded_at(ctx.state_dir, ctx.session_id)
    return silence >= _IDLE_COMPACTION_SECONDS


def pre_compact(ctx):
    pct = statusline_state.read_ctx(ctx.state_dir, ctx.session_id)
    if pct is not None and not _idle_compaction(ctx):
        statusline_state.record_compact_pct(ctx.state_dir, pct)
    bound = (
        identity.resolve_binding(ctx.conn, ctx.session_id) is not None
        or identity.resolve_adventurer(ctx.conn, ctx.session_id) is not None
    )
    return COMPACTION_INSTRUCTIONS if bound else None


def _nudge_text(ctx, binding, lead, tmux):
    if tmux.installed():
        return (
            "{}. Start nothing new; let in-flight runs finish, then run "
            '`guild handoff --respawn --in-flight "..." --learned "..."`. Nothing after it.'.format(lead)
        )
    return (
        "{}. Start nothing new; let in-flight runs finish, then run "
        '`guild handoff --in-flight "..." --learned "..."`. '
        "auto-respawn off: tmux not installed. "
        "Give the human the printed `guild revive --party {}` command, then nothing.".format(lead, binding["party"])
    )


def _session_title(ctx, binding, adventurer):
    if binding is not None:
        title = resume.generation_name(binding["party"], binding["generation"])
    elif adventurer is not None:
        title = identity.adventurer_label(adventurer["id"])
    else:
        return None
    if not session_info.needs_title(ctx.sessions_dir, ctx.session_id, title):
        return None
    return title


def prompt_submit(ctx, permission_mode, tmux):
    _spawn_due_jobs(ctx)
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is not None:
        party_commands.locate_if_changed(ctx, binding, permission_mode)
    adventurer = identity.resolve_adventurer(ctx.conn, ctx.session_id)
    message_lines, seq = inbox_commands.new_lines(ctx, binding)
    lines = inbox_commands.framed(message_lines)
    if binding is None and adventurer is None:
        marker = _hint_marker_path(ctx)
        if not marker.exists():
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
            lines = [UNBOUND_HINT] + lines
    lines = (
        lines
        + _ctx_nudge_lines(ctx, binding, tmux)
        + _membership_warning_lines(ctx, binding)
        + _pause_lines(ctx, binding)
    )
    with db.writing(ctx.conn):
        inbox_commands.advance_cursor(ctx.conn, identity.cursor_key(ctx.session_id), seq)
        _mark_working(ctx, _session_actor(ctx))
    text = "\n".join(lines)
    title = _session_title(ctx, binding, adventurer)
    if title is None:
        return text
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": text,
                "sessionTitle": title,
            }
        }
    )


def post_tool_use(ctx, tmux):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    message_lines, seq = inbox_commands.new_lines(ctx, binding)
    lines = inbox_commands.framed(message_lines)
    lines = (
        lines
        + _ctx_nudge_lines(ctx, binding, tmux)
        + _membership_warning_lines(ctx, binding)
        + _pause_lines(ctx, binding)
    )
    with db.writing(ctx.conn):
        inbox_commands.advance_cursor(ctx.conn, identity.cursor_key(ctx.session_id), seq)
        _mark_working(ctx, _session_actor(ctx))
    if not lines:
        return None
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": "\n".join(lines),
            }
        }
    )


_GIT_VALUE_GLOBAL_OPTIONS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env")
ASSIGNMENT_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def tokenize_command(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def push_segments(command):
    return [tokens for tokens in hook_segments(command) if tokens]


def _strip_ref_prefix(ref):
    prefix = "refs/heads/"
    if ref.startswith(prefix):
        return ref[len(prefix) :]
    return ref


def current_branch(cwd):
    try:
        result = subprocess.run(["git", "branch", "--show-current"], cwd=str(cwd), capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def git_global_options(tokens, default_cwd):
    target_dir = default_cwd
    index = 0
    while index < len(tokens) and tokens[index].startswith("-"):
        token = tokens[index]
        takes_value = token in _GIT_VALUE_GLOBAL_OPTIONS
        if token == "-C" and index + 1 < len(tokens):
            target_dir = tokens[index + 1]
        index += 2 if takes_value else 1
    return target_dir, tokens[index:]


def is_delete_push(push_args):
    if "--delete" in push_args or "-d" in push_args:
        return True
    refspecs = [tok for tok in push_args if not tok.startswith("-")][1:]
    return any(refspec.startswith(":") for refspec in refspecs)


def resolve_push_branch(push_args, target_dir):
    non_flag = [tok for tok in push_args if not tok.startswith("-")]
    if len(non_flag) >= 2:
        refspec = non_flag[1]
        source = refspec.split(":", 1)[0]
        return current_branch(target_dir) if source == "HEAD" else _strip_ref_prefix(source)
    return current_branch(target_dir)


def cd_destination(tokens, cwd):
    if not tokens or tokens[0] != "cd":
        return False, cwd
    if len(tokens) != 2 or tokens[1] == "-" or cwd is None:
        return True, None
    destination = Path(cwd) / Path(tokens[1]).expanduser()
    return True, destination if destination.is_dir() else None


_SEGMENT_BREAKS = frozenset(("&&", "||", ";", ";;", "|", "|&", "&", "(", ")", "{", "}", "!", "$("))
_REALM_WRAPPERS = ("nohup", "time", "exec", "xargs", "env", "command", "sudo", "timeout", "nice", "stdbuf")
_WRAPPER_VALUE_FLAGS = ("-s", "-k", "--signal", "--kill-after")
_WRAPPER_NUMBER_RE = re.compile(r"\d+(\.\d+)?[smhd]?")
_REALM_SHELLS = ("bash", "sh", "zsh", "dash")


def _skip_wrappers(tokens):
    while tokens:
        if ASSIGNMENT_TOKEN_RE.match(tokens[0]):
            tokens = tokens[1:]
            continue
        if Path(tokens[0]).name not in _REALM_WRAPPERS:
            return tokens
        tokens = tokens[1:]
        while tokens and (tokens[0].startswith("-") or _WRAPPER_NUMBER_RE.fullmatch(tokens[0])):
            tokens = tokens[2:] if tokens[0] in _WRAPPER_VALUE_FLAGS else tokens[1:]
    return tokens


def _is_shell_c_cluster(token):
    return token.startswith("-") and not token.startswith("--") and "c" in token[1:]


def hook_segments(command):
    segments = []
    current = []
    for token in tokenize_command(command) + [";"]:
        if token in _SEGMENT_BREAKS or set(token) <= set("&|;()"):
            segments.append(current)
            current = []
            continue
        current.append(token.lstrip("`"))
    expanded = []
    for raw in segments:
        tokens = _skip_wrappers(raw)
        if len(tokens) >= 3 and Path(tokens[0]).name in _REALM_SHELLS:
            cluster = next((index for index, token in enumerate(tokens[1:], 1) if _is_shell_c_cluster(token)), None)
            if cluster is not None and cluster + 1 < len(tokens):
                expanded.extend(hook_segments(tokens[cluster + 1]))
                continue
        expanded.append(tokens)
    return expanded


def deny_result(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
