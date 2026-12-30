import os
import subprocess

from guild import (
    db,
    events,
    handoff_prune,
    identity,
    localbase,
    names,
    notices,
    outputs,
    party_status,
    paths,
    pii,
    render,
    resume,
    timeutil,
    tmux_windows,
)
from guild.commands import claim as claim_commands
from guild.commands import memory as memory_commands
from guild.commands import next as next_commands
from guild.errors import GuildError

_AUTO_LEARNED = "none (automatic handoff)"

_BIND_POLLS = 90
_BIND_POLL_SECONDS = 1
_BOUND = "bound"
_PARTY_GONE = "party-gone"
_WINDOW_GONE = "window-gone"
_TIMED_OUT = "timed-out"

NEXT_STEP_TITLE = "Next step"
IN_FLIGHT_TITLE = "In flight"
LEARNED_TITLE = "Learned"


def _section(title, lines):
    return ["## {}".format(title), *lines, ""]


def _quest_lines(conn, party):
    quests = conn.execute(
        "SELECT slug, title FROM quests WHERE party = ? AND state = 'active' ORDER BY slug ASC",
        (party,),
    ).fetchall()
    return ["- {} — {}".format(row["slug"], row["title"]) for row in quests]


def _pr_lines(conn, party):
    rows = conn.execute("SELECT * FROM prs WHERE party = ? ORDER BY repo ASC, number ASC", (party,)).fetchall()
    return ["- {}".format(render.pr_line(row)) for row in rows]


def _ask_lines(conn, party):
    rows = conn.execute(
        "SELECT id, question FROM asks WHERE party = ? AND state = 'open' ORDER BY id ASC",
        (party,),
    ).fetchall()
    return ["- #{}: {}".format(row["id"], row["question"]) for row in rows]


def _notice_lines(conn, now, party):
    rows = [row for row in notices.active_notices(conn, now) if row["party"] == party]
    return ["- #{} ({}): {}".format(row["id"], timeutil.issued_label(row["created_at"]), row["text"]) for row in rows]


def _claim_lines(conn, now, party):
    rows = [row for row in claim_commands.list_claims(conn, now) if row["party"] == party]
    return ["- {} until {}".format(row["area"], row["expires_at"]) for row in rows]


def _render_handoff(ctx, binding, in_flight, learned, next_step):
    lines = ["# Handoff: {} (generation {})".format(binding["party"], binding["generation"]), ""]
    if next_step is not None:
        lines += _section(NEXT_STEP_TITLE, [next_step])
    lines += _section("Goal", render.party_goal_lines(ctx.conn, binding["party"]))
    lines += _section("Quest", _quest_lines(ctx.conn, binding["party"]))
    lines += _section("Next", ["- {}".format(line) for line in next_commands.run(ctx, binding, True, False)])
    lines += _section("PRs", _pr_lines(ctx.conn, binding["party"]))
    lines += _section("Open asks", _ask_lines(ctx.conn, binding["party"]))
    lines += _section("Active notices", _notice_lines(ctx.conn, ctx.now, binding["party"]))
    lines += _section("Claims", _claim_lines(ctx.conn, ctx.now, binding["party"]))
    lines += _section(IN_FLIGHT_TITLE, [in_flight])
    lines += _section(LEARNED_TITLE, [learned])
    return "\n".join(lines) + "\n"


def _with_reminder(text):
    return "{}\n{}".format(text, pii.BROADCAST_REMINDER)


def record_handoff(ctx, binding, in_flight, learned, auto, parked, next_step):
    party, generation = binding["party"], binding["generation"]
    content = _render_handoff(ctx, binding, in_flight, learned, next_step)
    handoffs_dir = paths.handoffs_dir()
    handoff_path = handoffs_dir / "{}-g{}.md".format(party, generation)
    handoffs_dir.mkdir(parents=True, exist_ok=True)
    handoff_path = names.ensure_within(handoff_path, handoffs_dir)
    handoff_path.write_text(content)
    payload = {"party": party, "generation": generation, "handoff_path": str(handoff_path), "auto": auto}
    if parked is not None:
        payload["parked"] = parked
    if next_step is not None:
        payload["next"] = next_step
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        party,
        ctx.session_id,
        binding["project"],
        "party.handed_off",
        "local",
        payload,
    )


def _write_handoff(ctx, binding, in_flight, learned, auto, parked, next_step):
    with db.writing(ctx.conn):
        record_handoff(ctx, binding, in_flight, learned, auto, parked, next_step)


def stored_next_step(conn, party_row):
    row = conn.execute(
        "SELECT handoff_next FROM leaders WHERE party = ? AND generation = ?",
        (party_row["name"], party_row["generation"]),
    ).fetchone()
    return None if row is None else row["handoff_next"]


def _for_memory(text):
    if len(text) <= pii.MEMORY_ITEM_MAX_LENGTH:
        return text
    return text[: pii.MEMORY_ITEM_MAX_LENGTH - 1] + "…"


def _launch_blocker(tmux, cwd):
    if not tmux.installed():
        return "tmux not found"
    if cwd is None:
        return "cwd unknown"
    if not os.path.isdir(cwd):
        return "cwd missing ({})".format(cwd)
    return None


def _record_launch(ctx, binding, window_id):
    with db.writing(ctx.conn):
        events.record(
            ctx.conn,
            ctx.now,
            ctx.origin,
            binding["party"],
            ctx.session_id,
            binding["project"],
            "leader.window_launched",
            "local",
            {"party": binding["party"], "generation": binding["generation"] + 1, "window_id": window_id},
        )


def _bind_status(conn, tmux, party, generation, old_session_id, new_window_id):
    row = conn.execute("SELECT generation, leader_session_id, state FROM parties WHERE name = ?", (party,)).fetchone()
    if row is None or row["state"] == "closed":
        return _PARTY_GONE
    if row["generation"] >= generation and row["leader_session_id"] != old_session_id:
        return _BOUND
    if not tmux_windows.window_in_session(tmux, new_window_id):
        return _WINDOW_GONE
    return None


def _awaiting_bind(conn, tmux, party, generation, old_session_id, new_window_id, sleep):
    for _ in range(_BIND_POLLS):
        status = _bind_status(conn, tmux, party, generation, old_session_id, new_window_id)
        if status is not None:
            return status
        sleep(_BIND_POLL_SECONDS)
    return _TIMED_OUT


def _closable_pane(tmux, tmux_pane, recorded_window):
    if tmux_pane is None or recorded_window is None:
        return None
    own_window = tmux_windows.window_id_of_pane(tmux, tmux_pane)
    if own_window != recorded_window:
        return None
    if not tmux_windows.window_in_session(tmux, own_window):
        return None
    return tmux_pane


def _launch_next_generation(ctx, binding, command, cwd, tmux):
    session_is_up = tmux_windows.session_exists(tmux)
    window_id = tmux_windows.create_window(tmux, binding["party"], cwd, command, session_is_up)
    if window_id is None:
        return None
    tmux_windows.pin_window_name(tmux, window_id)
    tmux_windows.set_session_options(tmux)
    _record_launch(ctx, binding, window_id)
    return window_id


def _close(ctx, binding, tmux, tmux_pane):
    recorded_window = tmux_windows.recorded_window(ctx.conn, binding["party"], binding["generation"])
    pane = _closable_pane(tmux, tmux_pane, recorded_window)
    label = "{}-g{}".format(binding["party"], binding["generation"])
    if pane is None:
        return _with_reminder(
            "handoff written for {}; not a window guild launched, close it yourself".format(label)
        ), None
    return _with_reminder("handoff written for {}; closing this pane".format(label)), pane


def _leader_row(conn, party, generation):
    return conn.execute(
        "SELECT cwd, permission_mode FROM leaders WHERE party = ? AND generation = ?", (party, generation)
    ).fetchone()


def _manual_text(binding, command, tmux):
    if not tmux.installed():
        return _with_reminder(command)
    return _with_reminder("guild revive --party {}\nwithout tmux, run instead:\n{}".format(binding["party"], command))


def _respawn(ctx, binding, model, recorded_window, tmux, tmux_pane, sleep):
    party, generation = binding["party"], binding["generation"]
    leader = _leader_row(ctx.conn, party, generation)
    command = resume.fresh_command(party, generation + 1, model, leader["permission_mode"], resume.RESUME_PROMPT)
    cwd = localbase.launch_dir(leader["cwd"])
    blocker = _launch_blocker(tmux, cwd)
    if blocker is None:
        window_id = _launch_next_generation(ctx, binding, command, cwd, tmux)
        blocker = "tmux could not create the window" if window_id is None else None
    if blocker is not None:
        return _with_reminder("respawn failed: {}; old session kept\n{}".format(blocker, command)), None
    status = _awaiting_bind(ctx.conn, tmux, party, generation + 1, ctx.session_id, window_id, sleep)
    if status == _PARTY_GONE:
        return _with_reminder("respawn: party '{}' is gone or closed; old session kept".format(party)), None
    if status == _WINDOW_GONE:
        return _with_reminder("respawn: new window exited before binding; old session kept"), None
    if status == _TIMED_OUT:
        return _with_reminder(
            "respawn: next generation did not bind within {}s; old window kept; new window {} left running".format(
                _BIND_POLLS * _BIND_POLL_SECONDS, window_id
            )
        ), None
    label = "{}-g{}".format(party, generation + 1)
    pane = _closable_pane(tmux, tmux_pane, recorded_window)
    if pane is None:
        return _with_reminder(
            "respawned: {} bound; close this terminal yourself and clear any session goal (/goal clear)".format(label)
        ), None
    return _with_reminder("respawned: {} bound in window {}; closing this pane".format(label, recorded_window)), pane


def require_next_line(next_step):
    if not next_step.strip():
        raise GuildError("--next must not be empty", 1)
    if "\n" in next_step or "\r" in next_step:
        raise GuildError("--next must be one line", 1)


def run(ctx, in_flight, learned, next_step, parked, model, respawn, close, tmux, tmux_pane, sleep):
    if not in_flight.strip():
        raise GuildError("--in-flight must not be empty", 1)
    if not learned.strip():
        raise GuildError("--learned must not be empty", 1)
    require_next_line(next_step)
    if respawn and close:
        raise GuildError("--respawn and --close cannot be combined", 1)
    binding = identity.require_binding(ctx.conn, ctx.session_id)
    recorded_window = tmux_windows.recorded_window(ctx.conn, binding["party"], binding["generation"])
    if respawn and recorded_window is None and not tmux.installed():
        raise GuildError("--respawn needs tmux, which is not installed; run guild handoff instead", 1)
    patterns = pii.project_patterns(ctx.projects_dir, binding["project"])
    pii.validate_field(in_flight, "--in-flight", pii.HANDOFF_FIELD_MAX_LENGTH, patterns)
    pii.validate_field(learned, "--learned", pii.HANDOFF_FIELD_MAX_LENGTH, patterns)
    pii.validate_field(next_step, "--next", pii.REASON_MAX_LENGTH, patterns)
    if parked is not None:
        if not parked.strip():
            raise GuildError("--parked must not be empty", 1)
        pii.validate_field(parked, "--parked", pii.REASON_MAX_LENGTH, patterns)
    memory_commands.add(ctx, _for_memory(learned))
    _write_handoff(
        ctx, binding, in_flight, learned, False, None if parked is None else parked.strip(), next_step.strip()
    )
    if respawn:
        return _respawn(ctx, binding, model, recorded_window, tmux, tmux_pane, sleep)
    if close:
        return _close(ctx, binding, tmux, tmux_pane)
    leader = _leader_row(ctx.conn, binding["party"], binding["generation"])
    command = resume.fresh_command(
        binding["party"],
        binding["generation"] + 1,
        model,
        None if leader is None else leader["permission_mode"],
        resume.RESUME_PROMPT,
    )
    return _manual_text(binding, command, tmux), None


def _dry_run_text(ctx):
    prune_plan = handoff_prune.plan(ctx, paths.handoffs_dir(), ctx.state_dir, outputs.base_dir())
    return "\n".join(handoff_prune.report_lines(prune_plan, True))


def _real_run_text(ctx):
    with handoff_prune.lock(ctx) as acquired:
        if not acquired:
            return "prune already running"
        prune_plan = handoff_prune.plan(ctx, paths.handoffs_dir(), ctx.state_dir, outputs.base_dir())
        result = handoff_prune.apply(ctx, prune_plan.actions)
    lines = handoff_prune.report_lines(prune_plan, False)
    lines.extend("skip {}: {}".format(action.label, action.reason) for action in result.skipped)
    return "\n".join(lines)


def run_prune(ctx, dry_run):
    if dry_run:
        return _dry_run_text(ctx)
    return _real_run_text(ctx)


def _run_git(args, cwd):
    try:
        result = subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def _is_git_repo(cwd):
    return _run_git(["rev-parse", "--git-dir"], cwd) is not None


def _branch(cwd):
    out = _run_git(["branch", "--show-current"], cwd)
    return None if out is None else (out.strip() or None)


def _uncommitted_count(cwd):
    out = _run_git(["status", "--porcelain"], cwd)
    if out is None:
        return None
    return len([line for line in out.splitlines() if line.strip()])


def _unpushed_count(cwd):
    out = _run_git(["rev-list", "--count", "@{u}..HEAD"], cwd)
    if out is None:
        return None
    stripped = out.strip()
    return int(stripped) if stripped.isdigit() else None


def _count_or_unknown(count, noun):
    if count is None:
        return "{} unknown".format(noun)
    return "{} {}".format(count, noun)


def _auto_in_flight(cwd):
    if cwd is None or not os.path.isdir(cwd) or not _is_git_repo(cwd):
        return "automatic handoff: worktree unknown"
    return "automatic handoff: branch {}, {}, {}".format(
        _branch(cwd) or "unknown",
        _count_or_unknown(_uncommitted_count(cwd), "uncommitted"),
        _count_or_unknown(_unpushed_count(cwd), "unpushed"),
    )


def write_auto(ctx, binding):
    leader = ctx.conn.execute(
        "SELECT cwd FROM leaders WHERE party = ? AND generation = ?",
        (binding["party"], binding["generation"]),
    ).fetchone()
    cwd = None if leader is None else leader["cwd"]
    in_flight = _auto_in_flight(cwd)
    patterns = pii.project_patterns(ctx.projects_dir, binding["project"])
    pii.validate_field(in_flight, "--in-flight", pii.HANDOFF_FIELD_MAX_LENGTH, patterns)
    _write_handoff(ctx, binding, in_flight, _AUTO_LEARNED, True, None, None)


def _party_row_for_handoff(conn, party):
    row = conn.execute("SELECT * FROM parties WHERE name = ?", (party,)).fetchone()
    if row is None:
        raise GuildError("unknown party '{}'".format(party), 1)
    if row["state"] == "closed":
        raise GuildError("party '{}' is closed".format(party), 1)
    return row


def run_for_party(ctx, party):
    names.validate_name(party, "party name")
    party_row = _party_row_for_handoff(ctx.conn, party)
    if party_status.has_live_leader(ctx, party_row):
        raise GuildError("party '{}' has a live leader: run `guild handoff` from that session instead".format(party), 1)
    binding = {"party": party_row["name"], "project": party_row["project"], "generation": party_row["generation"]}
    write_auto(ctx, binding)
    return "handoff written for '{}', generation {}".format(party_row["name"], party_row["generation"])
