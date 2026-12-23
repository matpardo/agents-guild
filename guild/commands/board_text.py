import textwrap

from guild import (
    config,
    health_jobs,
    ideas,
    identity,
    localbase,
    notices,
    officer,
    outputs,
    party_progress,
    party_status,
    party_waits,
    party_windows,
    raid_members,
    sanitize,
    session_info,
    solo_players,
    timeutil,
    tmux_windows,
)
from guild.commands import board, board_activity, board_asks, board_style, project_status, quest_board
from guild.commands import handoff as handoff_commands
from guild.commands import merge_queue as merge_queue_commands
from guild.commands import notice as notice_commands
from guild.commands import party_recap as party_recap_commands
from guild.commands import raid as raid_commands


def _checks_parts(pr_row):
    failing = pr_row["checks_failing"] or 0
    passing = pr_row["checks_passing"] or 0
    pending = pr_row["checks_pending"] or 0
    if failing == 0 and passing == 0 and pending == 0:
        return None
    return failing, passing, pending


def _checks_plain(pr_row):
    parts = _checks_parts(pr_row)
    if parts is None:
        return "no checks"
    text = "✗{} ✓{}".format(parts[0], parts[1])
    if parts[2] > 0:
        return "{} ⏳{}".format(text, parts[2])
    return text


def _checks_painted(painter, pr_row):
    parts = _checks_parts(pr_row)
    if parts is None:
        return painter.paint("no checks", "dim")
    failing_style = "red" if parts[0] > 0 else "dim"
    text = "{} {}".format(
        painter.paint("✗{}".format(parts[0]), failing_style),
        painter.paint("✓{}".format(parts[1]), "green"),
    )
    if parts[2] > 0:
        return "{} {}".format(text, painter.paint("⏳{}".format(parts[2]), "yellow"))
    return text


def _badges(ctx, pr_row):
    badges = [(pr_row["lifecycle"], board_style.LIFECYCLE_STYLES[pr_row["lifecycle"]])]
    for column, label, style in board_style.FLAG_STYLES:
        if column == "needs_ask_answer" and pr_row["open_ask_id"] is not None:
            badges.append(("{} (ask #{})".format(label, pr_row["open_ask_id"]), style))
        elif pr_row[column]:
            badges.append((label, style))
    return badges


def _card_prefix(pr_row):
    if pr_row["card"] is None:
        return ""
    return "{}  ".format(sanitize.strip_control_sequences(pr_row["card"]))


def _pr_lines(ctx, repo_clones, painter, pr_row, indent):
    badges = _badges(ctx, pr_row)
    status_plain = "{}  {}".format(" ".join(label for label, _ in badges), _checks_plain(pr_row))
    status_painted = "{}  {}".format(
        " ".join(painter.paint(label, style) for label, style in badges), _checks_painted(painter, pr_row)
    )
    plain_head = "● {}#{}  {}  {}{}".format(
        pr_row["repo"].split("/")[-1],
        pr_row["number"],
        status_plain,
        _card_prefix(pr_row),
        sanitize.strip_control_sequences(pr_row["what"]),
    )
    head_lines = textwrap.wrap(
        plain_head,
        width=max(painter.width, 40),
        initial_indent=indent,
        subsequent_indent=indent + "  ",
        break_on_hyphens=False,
    )
    head_lines[0] = head_lines[0].replace(status_plain, status_painted, 1)
    branch = board.optional_text(pr_row["branch"])
    if branch is not None:
        branch_lines = painter.wrap("branch: {}".format(branch), indent + "  ")
        head_lines = head_lines + [painter.paint(line, "dim") for line in branch_lines]
    behind = localbase.behind_label(repo_clones, pr_row)
    if behind is not None:
        head_lines = head_lines + [painter.paint(line, "dim") for line in painter.wrap(behind, indent + "  ")]
    waits = board.visible_waits(pr_row)
    if waits:
        head_lines = head_lines + painter.wrap("waits: {}".format(waits), indent + "  ")
    dates = timeutil.dates_label(pr_row["tracked_at"], pr_row["last_activity_at"])
    if dates is None:
        return head_lines
    return head_lines + [painter.paint(indent + "  " + dates, "dim")]


def _party_scoped_notices(ctx, party_filter):
    rows = notices.active_notices(ctx.conn, ctx.now)
    if party_filter is None:
        return rows
    return [row for row in rows if row["party"] == party_filter]


def _raid_scoped_notices(ctx, raid_name):
    scope = "raid:{}".format(raid_name)
    return [row for row in notices.active_notices(ctx.conn, ctx.now) if row["scope"] == scope]


def _notices_section(ctx, painter, rows):
    if not rows:
        return []
    new_count = notice_commands.count_new(rows)
    header = "NOTICES · {} active".format(len(rows))
    if new_count > 0:
        header = "{} ({} new)".format(header, new_count)
    lines = [painter.paint(header, "bold")]
    for row in rows:
        marker = painter.paint("new", "green") + " " if notice_commands.is_new(row) else ""
        flag = " " + painter.paint("flagged", "red") if board.notice_flagged(row) else ""
        lines.append(
            "  {}{} {}{} · {}".format(
                marker,
                painter.paint("#{}".format(row["id"]), "yellow"),
                painter.paint(identity.notice_author(row["party"], bool(row["unbound"]), bool(row["system"])), "cyan"),
                flag,
                painter.paint(
                    "{} · {} · {}".format(
                        timeutil.issued_label(row["created_at"]),
                        row["scope"],
                        timeutil.time_left_label(ctx.now, row["expires_at"]),
                    ),
                    "dim",
                ),
            )
        )
        lines.extend(painter.wrap(row["text"], "     "))
    lines.append("")
    return lines


def _dated(painter, text, dates):
    if dates is None:
        return text
    return "{}  {}".format(text, painter.paint(dates, "dim"))


def _task_lines(ctx, repo_clones, painter, task_row, task_prs):
    dates = board.row_dates(task_row)
    if task_row["state"] == "blocked":
        return [
            _dated(
                painter,
                painter.paint("    ■ blocked: {} — {}".format(task_row["tid"], task_row["blocked_reason"]), "red"),
                dates,
            )
        ]
    title = sanitize.strip_control_sequences(task_row["title"])
    if task_row["no_sdd"]:
        title = "{} (no sdd)".format(title)
    lines = [_dated(painter, "    ▶ {}  {}".format(painter.paint(task_row["tid"], "bold"), title), dates)]
    if task_row["summary"]:
        lines.extend(painter.paint(line, "dim") for line in painter.wrap(task_row["summary"], "        "))
    for pr_row in task_prs:
        lines.extend(_pr_lines(ctx, repo_clones, painter, pr_row, "        "))
    return lines


def _close_blocker_lines(painter, blockers):
    summary = "    can't close: drift ({} yours, {} other parties)".format(
        len(blockers["own"]), len(blockers["foreign"])
    )
    lines = [painter.paint(summary, "red")]
    lines.extend("      yours: {}".format(text) for text in blockers["own"])
    lines.extend(
        "      other parties: {} (party {})".format(item["text"], item["party"]) for item in blockers["foreign"]
    )
    return lines


def _discarded_count(conn, quest_slug):
    return conn.execute(
        "SELECT COUNT(*) FROM quest_tasks WHERE quest = ? AND state = 'discarded'", (quest_slug,)
    ).fetchone()[0]


def _quest_lines(ctx, repo_clones, painter, quest_row, prs_by_task):
    title = sanitize.strip_control_sequences(quest_row["title"])
    lines = [
        _dated(painter, "  {} — {}".format(painter.paint(quest_row["slug"], "bold"), title), board.row_dates(quest_row))
    ]
    task_rows = board.open_task_rows(ctx.conn, quest_row["slug"])
    queued = []
    for task_row in task_rows:
        if task_row["state"] == "queued":
            queued.append("{} (no sdd)".format(task_row["tid"]) if task_row["no_sdd"] else task_row["tid"])
            continue
        task_prs = prs_by_task.get((quest_row["slug"], task_row["tid"]), [])
        lines.extend(_task_lines(ctx, repo_clones, painter, task_row, task_prs))
    if queued:
        lines.append(painter.paint("    ○ queued: {}".format(", ".join(queued)), "dim"))
    discarded_count = _discarded_count(ctx.conn, quest_row["slug"])
    if discarded_count:
        lines.append(painter.paint("    ✕ {} discarded".format(discarded_count), "dim"))
    blockers = board.close_blockers(ctx, quest_row)
    if blockers is not None:
        lines.extend(_close_blocker_lines(painter, blockers))
    return lines


def _leader_text(conn, party_row):
    session_name = board.leader_session_name(conn, party_row["name"])
    if session_name:
        return session_name
    if party_row["leader_session_id"]:
        return "unnamed session {}".format(party_row["leader_session_id"][:8])
    return "no leader"


def _leader_label(ctx, party_row):
    session_name = _leader_text(ctx.conn, party_row)
    role = raid_commands.raid_role_label(raid_members.member_raids(ctx.conn, ctx.now, party_row["name"]))
    return "{} (gen {}, {}, {})".format(session_name, party_row["generation"], party_row["state"], role)


def _ctx_text(pressure):
    text = "  context: {}% (handoff at {}%".format(pressure["pct"], pressure["threshold"])
    if pressure["source"] != "configured":
        text += ", {}".format(pressure["source"])
    text += ")"
    if pressure["high"]:
        return text + " → run guild handoff"
    return text


def _plural(count, word):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def _remaining_line(painter, remaining):
    if remaining["all_done"]:
        return painter.paint("  remaining: all done", "green")
    text = "  remaining: {} ({} active, {} blocked, {} queued) in {}".format(
        _plural(remaining["pending"], "task"),
        remaining["active"],
        remaining["blocked"],
        remaining["queued"],
        _plural(len(remaining["quests"]), "quest"),
    )
    if remaining["extra_prs"]:
        text += " + {} outside quests".format(_plural(remaining["extra_prs"], "PR"))
    return painter.paint(text, "yellow")


def _party_cap_lines(painter, caps):
    lines = []
    if caps is None:
        return lines
    if caps["cap"] is not None:
        lines.append(painter.paint("  open PRs: {}/{}".format(caps["open"], caps["cap"]), "dim"))
    if caps["wait"] is not None:
        lines.append(painter.paint("  {}".format(caps["wait"]), "yellow"))
    return lines


def _project_lines(ctx, painter, party_rows, projects_by_name):
    lines = []
    for model in board.project_models(ctx, party_rows, projects_by_name):
        lines.append("{} {}".format(painter.paint("━━", "cyan"), painter.paint("project " + model["name"], "bold")))
        lines.extend(project_status.project_lines(model))
        lines.append("")
    return lines


def _bases_projects(projects_by_name, party_rows, party_filter, raid_filter):
    if party_filter is None and raid_filter is None:
        return [projects_by_name[name] for name in sorted(projects_by_name)]
    names = sorted({row["project"] for row in party_rows if row["project"] in projects_by_name})
    return [projects_by_name[name] for name in names]


def _bases_lines(ctx, projects):
    lines = [model["text"] for model in board.bases_model(ctx, projects)]
    if lines:
        lines.append("")
    return lines


def _quest_board_lines(ctx, painter, projects_by_name):
    lines = []
    for model in quest_board.models(ctx, projects_by_name):
        summary = quest_board.summary_lines(model)
        lines.append("{} {}".format(painter.paint("━━", "cyan"), painter.paint(summary[0], "bold")))
        lines.extend(summary[1:])
        lines.append("")
    return lines


def _claim_text(ctx, row):
    dates = board.row_dates(row)
    suffix = "" if dates is None else ", {}".format(dates)
    return "{} ({}{})".format(row["area"], timeutil.time_left_label(ctx.now, row["expires_at"]), suffix)


def _party_goal_lines(painter, party_row):
    if not party_row["goal"]:
        return [painter.paint("  no goal", "dim")]
    lines = painter.wrap("goal: {}".format(sanitize.strip_control_sequences(party_row["goal"])), "  ")
    if party_row["done_when"]:
        lines.extend(
            painter.wrap("done when: {}".format(sanitize.strip_control_sequences(party_row["done_when"])), "  ")
        )
    return lines


def _tmux_lines(painter, party_row, windows):
    if not windows:
        return []
    if len(windows) > 1:
        placed = ", ".join("{} (gen {})".format(window["target"], window["generation"]) for window in windows)
        return [painter.paint("  in {} tmux windows: {}".format(len(windows), placed), "red")]
    window = windows[0]
    suffix = "" if window["name"] == party_row["name"] else ' (window "{}")'.format(window["name"])
    return [painter.paint("  tmux: {}{}".format(window["target"], suffix), "dim")]


def _party_section(ctx, repo_clones, painter, party_row, project_config, panes):
    lines = [
        "{} {}  {}".format(
            painter.paint("━━", "cyan"),
            painter.paint("★ " * bool(party_row["starred"]) + party_row["name"], "bold"),
            painter.paint(_leader_label(ctx, party_row), "dim"),
        )
    ]
    dates = board.party_dates(ctx.conn, party_row)
    if dates is not None:
        lines.append(painter.paint("  " + dates, "dim"))
    if party_row["reason"]:
        lines.extend(painter.wrap("reason: {}".format(sanitize.strip_control_sequences(party_row["reason"])), "  "))
    lines.extend(_party_goal_lines(painter, party_row))
    status = party_status.derive(ctx, party_row)
    status_text = party_status.label_with_detail(ctx, status)
    idle = party_recap_commands.idle_label(ctx, party_row)
    if idle is not None and status["status"] != "parked":
        status_text = "{} | {}".format(status_text, idle)
    lines.append(painter.paint("  status: {}".format(status_text), board_style.STATUS_STYLES[status["status"]]))
    if idle is not None and party_recap_commands.ready_to_resume(ctx, party_row):
        lines.append(painter.paint("  " + party_recap_commands.READY_LABEL, "green"))
    next_step = handoff_commands.stored_next_step(ctx.conn, party_row) if idle is not None else None
    if next_step is not None:
        lines.append(painter.paint("  next: {}".format(sanitize.strip_control_sequences(next_step)), "dim"))
    if board.party_stopped_without_report(ctx, party_row):
        lines.append(painter.paint("  " + STOPPED_WITHOUT_REPORT, "red"))
    if board.party_stale_generation_live(ctx, party_row):
        lines.append(painter.paint("  " + STALE_GENERATION_ACTIVE, "red"))
    lines.extend(_tmux_lines(painter, party_row, party_windows.for_party(ctx.conn, ctx.sessions_dir, party_row, panes)))
    waits = party_waits.for_party(ctx, party_row)
    if waits:
        lines.append(painter.paint("  waits on: {}".format("; ".join(wait["label"] for wait in waits)), "yellow"))
    keep = officer.keep_for(ctx.conn, ctx.now, party_row["name"])
    if keep is not None:
        lines.append(painter.paint("  " + officer.keep_text(keep), "dim"))
    lines.append(_remaining_line(painter, party_progress.remaining(ctx.conn, party_row["name"])))
    order = party_progress.quest_order(ctx.conn, party_row["name"])
    if order is not None:
        lines.append(painter.paint("  " + party_progress.quest_order_text(order), "dim"))
    lines.extend(_party_cap_lines(painter, board.party_caps(ctx, party_row, project_config)))
    pressure = board.ctx_model(ctx, party_row, project_config)
    if pressure is not None:
        lines.append(painter.paint(_ctx_text(pressure), "red" if pressure["high"] else "dim"))
    resume_command = board.resume_command(ctx, party_row)
    if resume_command is not None:
        lines.append(painter.paint("  resume: {}".format(resume_command), "cyan"))
    next_ref = merge_queue_commands.next_to_merge(ctx.conn, {party_row["name"]})
    for text in merge_queue_commands.main_board_texts(ctx.conn, {party_row["name"]}):
        lines.append(painter.paint("  {}".format(text), "red"))
    if next_ref is not None:
        lines.append(painter.paint("  next to merge: {}".format(next_ref), "green"))
    pr_rows = board.party_pr_rows(ctx.conn, party_row["name"])
    prs_by_task = board.group_prs_by_task(pr_rows)
    quests = board.active_quests(ctx.conn, party_row["name"])
    for quest_row in quests:
        lines.extend(_quest_lines(ctx, repo_clones, painter, quest_row, prs_by_task))
    orphan_prs = board.orphan_pr_rows(ctx, quests, pr_rows)
    if orphan_prs:
        lines.append(painter.paint("  PRs outside active tasks", "dim"))
        for pr_row in orphan_prs:
            lines.extend(_pr_lines(ctx, repo_clones, painter, pr_row, "    "))
    claims = board.party_claims(ctx, party_row["name"])
    if claims:
        claim_text = ", ".join(_claim_text(ctx, row) for row in claims)
        lines.append(painter.paint("  claims: {}".format(claim_text), "dim"))
    for idea in ideas.linked_ideas(ctx, party_row["name"]):
        lines.append(
            painter.paint("  ideas: #{} {}".format(idea["id"], sanitize.strip_control_sequences(idea["title"])), "dim")
        )
    lines.extend(_outputs_lines(painter, board.outputs_model(party_row["project"], party_row["name"]), "  "))
    for followup in board.followup_models(ctx.conn, party_row["name"]):
        lines.append(
            painter.paint("  left: {} — {} ({})".format(followup["slug"], followup["title"], followup["state"]), "dim")
        )
    raids = raid_members.member_raids(ctx.conn, ctx.now, party_row["name"])
    if raids:
        raid_text = ", ".join(
            "{} ({}{})".format(
                row["raid"],
                "PAUSED, " if raid_commands.is_paused(ctx.conn, row["raid"]) else "",
                raid_commands.membership_label(ctx.now, row),
            )
            for row in raids
        )
        lines.append(painter.paint("  raids: {}".format(raid_text), "dim"))
    lines.append("")
    return lines


STOPPED_WITHOUT_REPORT = "stopped without report"
STALE_GENERATION_ACTIVE = "stale generation active: an older session of this party is still running"


def _stopped_lines(ctx, painter, party_rows):
    parties = [row for row in party_rows if board.party_stopped_without_report(ctx, row)]
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    adventurers = [row for row in board.adventurer_rows(ctx.conn) if session_info.adventurer_stopped(row, live_ids)]
    if not parties and not adventurers:
        return []
    lines = [painter.paint("STOPPED WITHOUT REPORT · {}".format(len(parties) + len(adventurers)), "bold")]
    for row in parties:
        lines.extend(painter.wrap("party {} · guild revive --party {}".format(row["name"], row["name"]), "  "))
    for row in adventurers:
        actions = "guild adventurer dismiss {}".format(row["id"])
        if session_info.adventurer_revivable(row, live_ids):
            actions = "guild revive --adventurer {}, or {}".format(row["id"], actions)
        label = "adventurer {} {}".format(row["id"], sanitize.strip_control_sequences(row["job"]))
        lines.extend(
            painter.wrap("{} · {} · {}".format(label, timeutil.dates_label(row["started_at"], None), actions), "  ")
        )
    lines.append("")
    return lines


def _adventurer_lines(ctx, repo_clones, painter):
    rows = board.adventurer_rows(ctx.conn)
    if not rows:
        return []
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    lines = [painter.paint("ADVENTURERS · {}".format(len(rows)), "bold")]
    for row in rows:
        parts = [row["project"], row["state"], row["task"] and "task " + row["task"]]
        lines.append(
            "  adventurer {} {} ({})".format(
                row["id"],
                sanitize.strip_control_sequences(row["job"]),
                ", ".join(part for part in parts if part),
            )
        )
        if row["reason"]:
            lines.extend(painter.wrap("reason: {}".format(sanitize.strip_control_sequences(row["reason"])), "    "))
        lines.append(painter.paint("    " + timeutil.dates_label(row["started_at"], row["done_at"]), "dim"))
        if session_info.adventurer_stopped(row, live_ids):
            lines.append(painter.paint("    " + STOPPED_WITHOUT_REPORT, "red"))
        if row["state"] == "done":
            lines.extend(painter.wrap("pending: {}".format(sanitize.strip_control_sequences(row["pending"])), "    "))
        for idea in ideas.linked_ideas_for_adventurer(ctx, row["id"]):
            lines.append(
                painter.paint(
                    "    ideas: #{} {}".format(idea["id"], sanitize.strip_control_sequences(idea["title"])), "dim"
                )
            )
        for pr_row in board.adventurer_pr_rows(ctx.conn, row["id"]):
            lines.extend(_pr_lines(ctx, repo_clones, painter, pr_row, "    "))
        adventurer_outputs = board.outputs_model(row["project"], outputs.adventurer_owner(row["id"]))
        lines.extend(_outputs_lines(painter, adventurer_outputs, "    "))
    lines.append("")
    return lines


def _health_job_lines(painter, projects_by_name, ctx):
    pending = health_jobs.pending_lines(health_jobs.models(ctx, projects_by_name))
    if not pending:
        return []
    return [painter.paint("HEALTH JOBS · {}".format(len(pending)), "bold"), *pending, ""]


def _solo_player_lines(painter, projects_by_name, ctx):
    rows = solo_players.models(ctx.conn, ctx.now, projects_by_name, session_info.live_session_ids(ctx.sessions_dir))
    if not rows:
        return []
    lines = [painter.paint("SOLO PLAYERS · {}".format(len(rows)), "bold")]
    shown_project = None
    for row in rows:
        if row["project"] != shown_project:
            shown_project = row["project"]
            lines.append("  {}".format(shown_project))
        lines.append(
            "  {} [{}] {} {}{} {} · on {} · retry {} · next run {}".format(
                row["name"],
                row["class"],
                row["repo"],
                row["state"],
                solo_players.state_detail(row),
                row["trigger"] or "no trigger",
                row["schedule"],
                row["retry_after"] or "none",
                solo_players.next_run_label(row),
            )
        )
        lines.append(
            "    last done {} · last pending {}".format(
                row["last_done"] or "never", sanitize.strip_control_sequences(row["last_pending"] or "none")
            )
        )
        lines.extend(solo_players.to_merge_lines(row))
        if row["state"] in ("due", "idle", "paused"):
            lines.append("    {}".format(row["launch"]))
    lines.append("")
    return lines


def _progress_lines(ctx, painter, party_rows):
    quests = []
    merged = {}
    for row in party_rows:
        quests.extend(party_progress.remaining(ctx.conn, row["name"])["quests"])
        for group in party_progress.blocked_groups(ctx.conn, row["name"]):
            merged.setdefault(group["reason"], []).extend(group["tids"])
    if not quests:
        return []
    done = sum(quest["done"] for quest in quests)
    total = sum(quest["total"] for quest in quests)
    percent = round(done * 100 / total) if total else 0
    lines = [painter.paint("PROGRESS · {}/{} tasks done ({}%)".format(done, total, percent), "bold")]
    lines.extend("  {} {}/{}".format(quest["slug"], quest["done"], quest["total"]) for quest in quests)
    for reason, tids in sorted(merged.items(), key=lambda item: (-len(item[1]), item[0] or "")):
        lines.append("  blocked {} — {}".format(len(tids), reason))
    return [*lines, ""]


def _party_rows_for_names(conn, party_names):
    if not party_names:
        return []
    placeholders = ", ".join("?" for _ in party_names)
    query = "SELECT * FROM parties WHERE name IN ({}) ORDER BY name ASC".format(placeholders)
    return conn.execute(query, tuple(party_names)).fetchall()


def _raid_next_to_merge_lines(ctx, painter, party_names):
    next_ref = merge_queue_commands.next_to_merge(ctx.conn, party_names)
    lines = [painter.paint(text, "red") for text in merge_queue_commands.main_board_texts(ctx.conn, party_names)]
    if next_ref is not None:
        lines.append(painter.paint("next to merge: {}".format(next_ref), "green"))
    if not lines:
        return []
    return lines + [""]


def _outputs_lines(painter, model, indent):
    if not model["files"]:
        return []
    return [painter.paint("{}outputs: {} file(s) in {}".format(indent, len(model["files"]), model["dir"]), "dim")]


def _ready_item_lines(painter, item):
    suffix = " · review first" if item["review_first"] else ""
    lines = painter.wrap("{} {} · {}{}".format(item["ref"], item["title"], item["party"], suffix), "  ")
    for note in item["notes"]:
        lines.extend(painter.wrap("note: {}".format(note), "    "))
    return lines


def _solo_ready_items(ctx, party_filter, raid_filter):
    if party_filter is not None or raid_filter is not None:
        return []
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    return solo_players.ready_to_merge(ctx.conn, projects_by_name)


def _live_scopes(ctx):
    party_rows = ctx.conn.execute("SELECT name FROM parties WHERE state != 'closed'").fetchall()
    scopes = merge_queue_commands.board_scopes(ctx.conn, ctx.now, {row["name"] for row in party_rows})
    return scopes + merge_queue_commands.fixes_main_scopes(ctx.conn)


def _ready_for_you_refs(ctx):
    items = merge_queue_commands.ready_for_you(ctx.conn, ctx.projects_dir, _live_scopes(ctx))
    solo = _solo_ready_items(ctx, None, None)
    return {item["ref"] for item in items} | {entry["ref"] for entry in solo}


def _ready_for_you_lines(ctx, painter, party_filter, raid_filter):
    items = merge_queue_commands.ready_for_you(ctx.conn, ctx.projects_dir, _live_scopes(ctx))
    if party_filter is not None:
        items = [item for item in items if item["party"] == party_filter]
    if raid_filter is not None:
        items = [item for item in items if "raid:{}".format(raid_filter) in item["scopes"]]
    solo = _solo_ready_items(ctx, party_filter, raid_filter)
    if not items and not solo:
        return [painter.paint("READY FOR YOU · nothing", "green"), ""]
    lines = [painter.paint("READY FOR YOU · {}".format(len(items) + len(solo)), "bold")]
    for item in items:
        lines.extend(_ready_item_lines(painter, item))
    for entry in solo:
        lines.extend(painter.wrap("{} {} · from {}".format(entry["ref"], entry["title"], entry["name"]), "  "))
    lines.append("")
    return lines


def _ready_for_review_lines(ctx, painter, party_filter, raid_filter, party_names):
    items = merge_queue_commands.ready_for_review(ctx.conn, ctx.projects_dir, _ready_for_you_refs(ctx))
    if party_filter is not None:
        items = [item for item in items if item["party"] == party_filter]
    if raid_filter is not None:
        items = [item for item in items if item["party"] in party_names]
    if not items:
        return [painter.paint("READY FOR REVIEW · nothing", "green"), ""]
    lines = [painter.paint("READY FOR REVIEW · {}".format(len(items)), "bold")]
    for item in items:
        head = "{} {} · {} · {}".format(item["ref"], item["title"], item["owner"], item["human_state"])
        lines.extend(painter.wrap(head, "  "))
        if item["missing"]:
            missing = painter.wrap("missing: {}".format("; ".join(item["missing"])), "    ")
            lines.extend(painter.paint(line, "dim") for line in missing)
    lines.append("")
    return lines


def render_board(ctx, tmux, party_filter, raid_filter, color, width):
    painter = board_style.Painter(color, width)
    panes = tmux_windows.pane_targets(tmux)
    if raid_filter is not None:
        members = raid_commands.require_active_raid(ctx.conn, ctx.now, raid_filter)
        party_names = {row["party"] for row in members}
        party_rows = _party_rows_for_names(ctx.conn, party_names)
        notice_rows = _raid_scoped_notices(ctx, raid_filter)
    elif party_filter is not None:
        party_names = {party_filter}
        party_rows = ctx.conn.execute("SELECT * FROM parties WHERE name = ?", (party_filter,)).fetchall()
        notice_rows = _party_scoped_notices(ctx, party_filter)
    else:
        party_names = None
        party_rows = ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed' ORDER BY name ASC").fetchall()
        notice_rows = _party_scoped_notices(ctx, None)
    lines = []
    if raid_filter is not None and raid_commands.is_paused(ctx.conn, raid_filter):
        lines.extend([painter.paint("raid {} PAUSED".format(raid_filter), "red"), ""])
    if raid_filter is not None:
        lines.extend(_raid_next_to_merge_lines(ctx, painter, party_names))
    if party_names is not None:
        lines.extend(_progress_lines(ctx, painter, party_rows))
        lines.extend(
            board_activity.daily_task_lines(
                painter, "TASKS PER DAY", board_activity.summed_daily_tasks(ctx, party_rows)
            )
        )
    else:
        lines.extend(board_activity.guild_activity_lines(ctx, painter))
    lines.extend(board_asks.render_asks(ctx, party_names, color, width, False))
    if party_filter is None and raid_filter is None:
        lines.extend(_stopped_lines(ctx, painter, party_rows))
    lines.extend(_ready_for_you_lines(ctx, painter, party_filter, raid_filter))
    lines.extend(_ready_for_review_lines(ctx, painter, party_filter, raid_filter, party_names))
    lines.extend(_notices_section(ctx, painter, notice_rows))
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    repo_clones = localbase.repo_clones(projects_by_name.values())
    if party_filter is None and raid_filter is None:
        lines.extend(_adventurer_lines(ctx, repo_clones, painter))
        lines.extend(_health_job_lines(painter, projects_by_name, ctx))
        lines.extend(_solo_player_lines(painter, projects_by_name, ctx))
    lines.extend(_bases_lines(ctx, _bases_projects(projects_by_name, party_rows, party_filter, raid_filter)))
    lines.extend(_project_lines(ctx, painter, party_rows, projects_by_name))
    lines.extend(_quest_board_lines(ctx, painter, projects_by_name))
    for party_row in sorted(party_rows, key=lambda row: party_recap_commands.board_order_key(ctx, row)):
        lines.extend(
            _party_section(ctx, repo_clones, painter, party_row, projects_by_name.get(party_row["project"]), panes)
        )
    return lines
