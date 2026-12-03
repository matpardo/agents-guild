import json
import shlex
import textwrap
from datetime import timedelta

from guild import (
    ask_legibility,
    ask_share,
    config,
    ctx_pressure,
    dungeon_tree,
    final_report,
    health_jobs,
    ideas,
    identity,
    links,
    localbase,
    merge_queue,
    notices,
    party_progress,
    party_status,
    party_waits,
    paths,
    pii,
    pr_asks,
    raid_members,
    resume,
    sanitize,
    session_info,
    session_status,
    solo_channel,
    solo_players,
    timeutil,
    version,
    work_queue,
)
from guild.commands import base_pause as base_pause_commands
from guild.commands import brief as brief_commands
from guild.commands import claim as claim_commands
from guild.commands import drift as drift_commands
from guild.commands import idea as idea_commands
from guild.commands import memory as memory_commands
from guild.commands import merge_queue as merge_queue_commands
from guild.commands import notice as notice_commands
from guild.commands import project_status, quest_board
from guild.commands import quest as quest_commands
from guild.commands import raid as raid_commands
from guild.commands import realm as realm_commands
from guild.errors import GuildError
from guild.realm import clientconfig

_ANSWERED_PAGE_SIZE = 10
_DAILY_TASK_DAYS = 15
_ADVENTURERS_CONTRIBUTOR = "(adventurers)"

_STYLES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "cyan": "36",
    "magenta": "35",
}

_FLAG_STYLES = (
    ("fixes_main", "fixes-main", "red"),
    ("fixes_flaky", "fixes-flaky", "cyan"),
    ("needs_ask_answer", "needs-ask-answer", "red"),
    ("needs_human_pr_review", "needs-human-pr-review", "yellow"),
    ("blocked_external", "blocked-external", "yellow"),
)


_STATUS_STYLES = {
    "waiting-permission": "red",
    "waiting-ask": "yellow",
    "waiting-human": "yellow",
    "waiting-input": "red",
    "waiting-limit": "magenta",
    "waiting-sub-agents": "dim",
    "waiting-background": "dim",
    "stopped-with-work": "cyan",
    "working": "green",
    "done": "dim",
    "unknown": "dim",
    "idle": "dim",
    "queued": "cyan",
    "parked": "magenta",
    "blocked": "red",
    "closed": "dim",
}

_LIFECYCLE_STYLES = {
    "converging": "yellow",
    "ready": "green",
    "draft": "dim",
    "merged": "magenta",
    "closed": "dim",
}


class _Painter:
    def __init__(self, color, width):
        self.color = color
        self.width = width

    def paint(self, text, style):
        text = sanitize.strip_control_sequences(text)
        if not self.color:
            return text
        return "\033[{}m{}\033[0m".format(_STYLES[style], text)

    def wrap(self, text, indent):
        text = sanitize.strip_control_sequences(text)
        return textwrap.wrap(
            text,
            width=max(self.width, 40),
            initial_indent=indent,
            subsequent_indent=indent,
            break_on_hyphens=False,
        )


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
    badges = [(pr_row["lifecycle"], _LIFECYCLE_STYLES[pr_row["lifecycle"]])]
    for column, label, style in _FLAG_STYLES:
        if column == "needs_ask_answer" and pr_row["open_ask_id"] is not None:
            badges.append(("{} (ask #{})".format(label, pr_row["open_ask_id"]), style))
        elif pr_row[column]:
            badges.append((label, style))
    return badges


def _visible_waits(pr_row):
    if pr_row["lifecycle"] in ("merged", "closed"):
        return None
    return pr_row["waits"]


def _card_prefix(pr_row):
    if pr_row["card"] is None:
        return ""
    return "{}  ".format(sanitize.strip_control_sequences(pr_row["card"]))


def _behind_label(repo_clones, pr_row):
    clone = repo_clones.get(pr_row["repo"])
    branch = _optional_text(pr_row["branch"])
    if clone is None or branch is None or pr_row["lifecycle"] in ("merged", "closed"):
        return None
    base = _optional_text(pr_row["base_branch"]) or clone["base"]
    if base is None:
        return None
    behind = localbase.branch_behind(clone["path"], branch, base)
    if not behind:
        return None
    return "{} behind {}".format(behind, base)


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
    branch = _optional_text(pr_row["branch"])
    if branch is not None:
        branch_lines = painter.wrap("branch: {}".format(branch), indent + "  ")
        head_lines = head_lines + [painter.paint(line, "dim") for line in branch_lines]
    behind = _behind_label(repo_clones, pr_row)
    if behind is not None:
        head_lines = head_lines + [painter.paint(line, "dim") for line in painter.wrap(behind, indent + "  ")]
    waits = _visible_waits(pr_row)
    if waits:
        head_lines = head_lines + painter.wrap("waits: {}".format(waits), indent + "  ")
    dates = timeutil.dates_label(pr_row["tracked_at"], pr_row["last_activity_at"])
    if dates is None:
        return head_lines
    return head_lines + [painter.paint(indent + "  " + dates, "dim")]


def _pr_ref_blocked(conn, ref):
    repo, number = ref[len("pr:") :].rsplit("#", 1)
    row = conn.execute("SELECT lifecycle FROM prs WHERE repo = ? AND number = ?", (repo, int(number))).fetchone()
    if row is None:
        return True
    return row["lifecycle"] not in ("merged", "closed")


def _task_ref_blocked(conn, ref):
    quest, tid = ref[len("task:") :].split("/", 1)
    row = conn.execute("SELECT state FROM quest_tasks WHERE quest = ? AND tid = ?", (quest, tid)).fetchone()
    if row is None:
        return True
    return row["state"] not in ("done", "discarded")


def _blocked_ref_count(conn, ref_list):
    count = 0
    for ref in ref_list:
        if ref.startswith("card:"):
            continue
        blocked = _pr_ref_blocked(conn, ref) if ref.startswith("pr:") else _task_ref_blocked(conn, ref)
        if blocked:
            count += 1
    return count


def _ask_text_lines(painter, text, plain_style):
    styles = (plain_style, lambda inner: painter.paint(inner, "bold")) if painter.color else None
    return ask_legibility.ask_text_lines(text, "       ", max(painter.width, 40), styles)


def _ask_detail_lines(painter, conn, row):
    ref_list = json.loads(row["refs"])
    blocked_count = _blocked_ref_count(conn, ref_list)
    lines = [
        "  {} {} · {}".format(
            painter.paint("#{}".format(row["id"]), "red"),
            painter.paint(row["party"], "cyan"),
            painter.paint(row["question"], "bold"),
        )
    ]
    lines.extend(_ask_text_lines(painter, row["context"], lambda inner: painter.paint(inner, "dim")))
    option_list = json.loads(row["options"])
    if option_list:
        lines.append("     options: {}".format(" | ".join(option_list)))
    if row["recommend"] is not None:
        lines.append("     recommend:")
        lines.extend(_ask_text_lines(painter, row["recommend"], str))
    lines.append(painter.paint("     refs: {}".format(", ".join(ref_list)), "dim"))
    if blocked_count > 0:
        blocks_text = "blocks: {} of {} refs still open".format(blocked_count, len(ref_list))
    else:
        blocks_text = "blocks: 0 of {} refs still open (may be stale)".format(len(ref_list))
    lines.append(painter.paint("     {}".format(blocks_text), "dim"))
    lines.append(painter.paint("     " + _ask_dates(row), "dim"))
    lines.append(painter.paint('     → guild answer {} "..."'.format(row["id"]), "dim"))
    lines.append("")
    return lines


def _ask_dates(row):
    return timeutil.dates_label(row["created_at"], row["answered_at"])


def _ask_summary_lines(painter, conn, row):
    ref_list = json.loads(row["refs"])
    blocked_count = _blocked_ref_count(conn, ref_list)
    option_list = json.loads(row["options"])
    options_text = "  [{}]".format(" | ".join(option_list)) if option_list else ""
    blocks_text = "  · blocks {}".format(blocked_count) if blocked_count > 0 else ""
    wrapped = painter.wrap("{} · {}{}{}".format(row["party"], row["question"], options_text, blocks_text), "      ")
    first = "  {} {}".format(painter.paint("#{}".format(row["id"]), "red"), wrapped[0].strip())
    return [first] + wrapped[1:] + [painter.paint("      " + _ask_dates(row), "dim")]


def _sorted_open_asks(conn, party_names):
    rows = conn.execute("SELECT * FROM asks WHERE state = 'open' ORDER BY id ASC").fetchall()
    if party_names is not None:
        rows = [row for row in rows if row["party"] in party_names]
    return rows


def _needs_you_heading(ask_count, blocked_count, waiting_human_count, ctx_high_count, solo_count):
    parts = []
    if ask_count:
        parts.append("{} {}".format(ask_count, "open ask" if ask_count == 1 else "open asks"))
    if blocked_count:
        parts.append("{} blocked".format(blocked_count))
    if waiting_human_count:
        parts.append("{} waiting human".format(waiting_human_count))
    if ctx_high_count:
        parts.append("{} context high".format(ctx_high_count))
    if solo_count:
        parts.append("{} solo".format(solo_count))
    return "NEEDS YOU · {}".format(" · ".join(parts))


def _blocked_line(ctx, painter, row):
    status = {"status": "waiting-permission", "since": row["since"], "detail": row["detail"]}
    text = "  ⏸ {} {}".format(row["party"], party_status.label(ctx, status))
    if row["detail"]:
        text = '{}: "{}"'.format(text, row["detail"])
    return painter.paint(text, "red")


def _waiting_human_parties(ctx, party_names):
    party_rows = ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed' ORDER BY name ASC").fetchall()
    waiting = []
    for party_row in party_rows:
        if party_names is not None and party_row["name"] not in party_names:
            continue
        status = party_status.derive(ctx, party_row)
        if status["status"] == "waiting-human":
            waiting.append((party_row["name"], status))
    return waiting


def _waiting_human_line(ctx, painter, party, status):
    text = "  ⏳ {} {}: {}".format(party, party_status.label(ctx, status), status["detail"])
    return painter.paint(text, "yellow")


def _ctx_high_parties(ctx, party_names):
    party_rows = ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed'").fetchall()
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    names_over_threshold = []
    for party_row in party_rows:
        if party_names is not None and party_row["name"] not in party_names:
            continue
        pressure = _ctx_model(ctx, party_row, projects_by_name.get(party_row["project"]))
        if pressure is not None and pressure["high"]:
            names_over_threshold.append(party_row["name"])
    return names_over_threshold


def _solo_needs_human(ctx, party_names):
    if party_names is not None:
        return []
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    return solo_players.needs_human(ctx.conn, ctx.now, projects_by_name, live_ids)


def _solo_line(painter, entry):
    text = "  ⚑ {} [{}] {}: {}".format(entry["name"], entry["class"], entry["repo"], entry["pending"])
    return painter.paint(text, "red")


def render_asks(ctx, party_names, color, width, detailed):
    painter = _Painter(color, width)
    rows = _sorted_open_asks(ctx.conn, party_names)
    blocked = session_status.blocked_rows(ctx.conn, party_names)
    waiting_human = _waiting_human_parties(ctx, party_names)
    ctx_high = _ctx_high_parties(ctx, party_names)
    solo = _solo_needs_human(ctx, party_names)
    if not rows and not blocked and not waiting_human and not ctx_high and not solo:
        return [painter.paint("NEEDS YOU · nothing", "green"), ""]
    lines = [
        painter.paint(_needs_you_heading(len(rows), len(blocked), len(waiting_human), len(ctx_high), len(solo)), "bold")
    ]
    lines.extend(_blocked_line(ctx, painter, row) for row in blocked)
    lines.extend(_waiting_human_line(ctx, painter, party, status) for party, status in waiting_human)
    lines.extend(_solo_line(painter, entry) for entry in solo)
    if detailed:
        for row in rows:
            lines.extend(_ask_detail_lines(painter, ctx.conn, row))
        return lines
    for row in rows:
        lines.extend(_ask_summary_lines(painter, ctx.conn, row))
    if rows:
        lines.append(painter.paint('  → guild asks (context) · guild answer <id> "..."', "dim"))
    lines.append("")
    return lines


def _all_ask_rows(conn, party, since_cutoff):
    rows = conn.execute("SELECT * FROM asks ORDER BY id ASC").fetchall()
    if party is not None:
        rows = [row for row in rows if row["party"] == party]
    if since_cutoff is not None:
        rows = [row for row in rows if timeutil.from_iso(row["created_at"]) >= since_cutoff]
    return rows


def _all_asks_heading(rows):
    counts = {"open": 0, "answered": 0, "dismissed": 0}
    for row in rows:
        counts[row["state"]] += 1
    return "ASKS · {} ({} open · {} answered · {} dismissed)".format(
        len(rows), counts["open"], counts["answered"], counts["dismissed"]
    )


def _all_ask_lines(painter, row):
    state_style = {"open": "red", "answered": "green", "dismissed": "dim"}[row["state"]]
    lines = [
        "  {} {} · {} · {}".format(
            painter.paint("#{}".format(row["id"]), "red"),
            painter.paint(row["party"], "cyan"),
            painter.paint(row["state"], state_style),
            painter.paint(row["question"], "bold"),
        )
    ]
    if row["state"] == "answered":
        lines.append("     answer:")
        lines.extend(_ask_text_lines(painter, row["answer"], str))
    return lines + [painter.paint("     " + _ask_dates(row), "dim")]


def render_all_asks(ctx, party, since_cutoff, color, width):
    painter = _Painter(color, width)
    _check_party_known(ctx.conn, party)
    rows = _all_ask_rows(ctx.conn, party, since_cutoff)
    if not rows:
        return [painter.paint("ASKS · nothing", "green"), ""]
    lines = [painter.paint(_all_asks_heading(rows), "bold")]
    for row in rows:
        lines.extend(_all_ask_lines(painter, row))
    lines.append("")
    return lines


def _answered_ask_rows(conn, party, since_cutoff):
    rows = [row for row in _all_ask_rows(conn, party, since_cutoff) if row["state"] == "answered"]
    return sorted(rows, key=lambda row: (row["answered_at"] or "", row["id"]), reverse=True)


def _check_party_known(conn, party):
    if party is None:
        return
    if conn.execute("SELECT name FROM parties WHERE name = ?", (party,)).fetchone() is None:
        raise GuildError("unknown party '{}'".format(party), 1)


def _answered_page(conn, party, since_cutoff, page):
    _check_party_known(conn, party)
    rows = _answered_ask_rows(conn, party, since_cutoff)
    if not rows:
        return [], 0, 0
    page_count = -(-len(rows) // _ANSWERED_PAGE_SIZE)
    if page < 1 or page > page_count:
        raise GuildError("page {} out of range, 1-{}".format(page, page_count), 1)
    start = (page - 1) * _ANSWERED_PAGE_SIZE
    return rows[start : start + _ANSWERED_PAGE_SIZE], len(rows), page_count


def render_answered_asks(ctx, party, since_cutoff, page, color, width):
    painter = _Painter(color, width)
    page_rows, total, page_count = _answered_page(ctx.conn, party, since_cutoff, page)
    if total == 0:
        return [painter.paint("ANSWERED · nothing", "green"), ""]
    lines = [painter.paint("ANSWERED · {} · page {}/{}".format(total, page, page_count), "bold")]
    for row in page_rows:
        lines.extend(_all_ask_lines(painter, row))
    if page < page_count:
        lines.append(painter.paint("  → guild asks --answered --page {}".format(page + 1), "dim"))
    lines.append("")
    return lines


def answered_asks_model(conn, page):
    page_rows, total, page_count = _answered_page(conn, None, None, page)
    return {
        "page": page,
        "page_count": page_count,
        "total": total,
        "asks": [_answered_ask_model(row) for row in page_rows],
    }


def _answered_ask_model(row):
    return {
        "id": row["id"],
        "party": row["party"],
        "question": sanitize.strip_control_sequences(row["question"]),
        "answer": _optional_text(row["answer"]),
        "answered_at": row["answered_at"],
        "dates": _ask_dates(row),
        "share": _share_model(row),
    }


def _party_scoped_notices(ctx, party_filter):
    rows = notices.active_notices(ctx.conn, ctx.now)
    if party_filter is None:
        return rows
    return [row for row in rows if row["party"] == party_filter]


def _raid_scoped_notices(ctx, raid_name):
    scope = "raid:{}".format(raid_name)
    return [row for row in notices.active_notices(ctx.conn, ctx.now) if row["scope"] == scope]


def _notice_flagged(row):
    author = identity.notice_author(row["party"], bool(row["unbound"]), bool(row["system"]))
    return author != identity.HUMAN_LABEL and pii.looks_instruction_like(row["text"])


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
        flag = " " + painter.paint("flagged", "red") if _notice_flagged(row) else ""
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


def _row_dates(row):
    return timeutil.dates_label(row["created_at"], row["updated_at"])


def _dated(painter, text, dates):
    if dates is None:
        return text
    return "{}  {}".format(text, painter.paint(dates, "dim"))


def _task_lines(ctx, repo_clones, painter, task_row, task_prs):
    dates = _row_dates(task_row)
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


def _open_task_rows(conn, quest_slug):
    return conn.execute(
        "SELECT * FROM quest_tasks WHERE quest = ? AND state NOT IN ('done', 'discarded') ORDER BY tid ASC",
        (quest_slug,),
    ).fetchall()


def _close_blockers(ctx, quest_row):
    if quest_row["epic"] is None:
        return None
    if _open_task_rows(ctx.conn, quest_row["slug"]):
        return None
    has_tasks = ctx.conn.execute("SELECT 1 FROM quest_tasks WHERE quest = ? LIMIT 1", (quest_row["slug"],)).fetchone()
    if has_tasks is None:
        return None
    split = drift_commands.epic_findings_by_owner(ctx.conn, quest_row["project"], quest_row["epic"], quest_row["party"])
    if not split["own"] and not split["foreign"]:
        return None
    return split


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


def _followup_models(conn, party):
    return [
        {
            "slug": row["slug"],
            "title": sanitize.strip_control_sequences(row["title"]),
            "state": final_report.left_quest_state(row),
        }
        for row in final_report.left_quests(conn, party)
    ]


def _quest_lines(ctx, repo_clones, painter, quest_row, prs_by_task):
    title = sanitize.strip_control_sequences(quest_row["title"])
    lines = [
        _dated(painter, "  {} — {}".format(painter.paint(quest_row["slug"], "bold"), title), _row_dates(quest_row))
    ]
    task_rows = _open_task_rows(ctx.conn, quest_row["slug"])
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
    blockers = _close_blockers(ctx, quest_row)
    if blockers is not None:
        lines.extend(_close_blocker_lines(painter, blockers))
    return lines


def _finished_with_task(ctx, pr_row):
    if pr_row["lifecycle"] not in ("merged", "closed"):
        return False
    task_row = ctx.conn.execute(
        "SELECT state FROM quest_tasks WHERE quest = ? AND tid = ?",
        (pr_row["task_quest"], pr_row["task_tid"]),
    ).fetchone()
    return task_row is None or task_row["state"] in ("done", "discarded")


def _visible_task_keys(ctx, quests):
    keys = set()
    for quest_row in quests:
        rows = ctx.conn.execute(
            "SELECT tid FROM quest_tasks WHERE quest = ? AND state IN ('active', 'blocked')",
            (quest_row["slug"],),
        ).fetchall()
        keys.update((quest_row["slug"], row["tid"]) for row in rows)
    return keys


def _leader_session_name(conn, party_name):
    leader = conn.execute(
        "SELECT session_name FROM leaders WHERE party = ? ORDER BY generation DESC LIMIT 1",
        (party_name,),
    ).fetchone()
    if leader is None:
        return None
    return leader["session_name"]


def _leader_text(conn, party_row):
    session_name = _leader_session_name(conn, party_row["name"])
    if session_name:
        return session_name
    if party_row["leader_session_id"]:
        return "unnamed session {}".format(party_row["leader_session_id"][:8])
    return "no leader"


def _party_dates(conn, party_row):
    row = conn.execute(
        "SELECT started_at FROM leaders WHERE party = ? AND generation = 1", (party_row["name"],)
    ).fetchone()
    if row is None:
        return None
    return timeutil.dates_label(row["started_at"], party_row["updated_at"])


def _leader_label(ctx, party_row):
    session_name = _leader_text(ctx.conn, party_row)
    role = raid_commands.raid_role_label(raid_members.member_raids(ctx.conn, ctx.now, party_row["name"]))
    return "{} (gen {}, {}, {})".format(session_name, party_row["generation"], party_row["state"], role)


def _party_pr_rows(conn, party_name):
    return conn.execute(
        pr_asks.PRS_WITH_ASK_SQL + " WHERE party = ? ORDER BY repo ASC, number ASC", (party_name,)
    ).fetchall()


def _prs_by_task(pr_rows):
    result = {}
    for pr_row in pr_rows:
        result.setdefault((pr_row["task_quest"], pr_row["task_tid"]), []).append(pr_row)
    return result


def _active_quests(conn, party_name):
    return conn.execute(
        "SELECT * FROM quests WHERE party = ? AND state = 'active' ORDER BY slug ASC", (party_name,)
    ).fetchall()


def _orphan_pr_rows(ctx, quests, pr_rows):
    visible_keys = _visible_task_keys(ctx, quests)
    return [
        pr_row
        for pr_row in pr_rows
        if (pr_row["task_quest"], pr_row["task_tid"]) not in visible_keys and not _finished_with_task(ctx, pr_row)
    ]


def _party_claims(ctx, party_name):
    return [row for row in claim_commands.list_claims(ctx.conn, ctx.now) if row["party"] == party_name]


def _ctx_model(ctx, party_row, project_config):
    return ctx_pressure.for_party(ctx, party_row, config.load_global(paths.global_config_path()), project_config)


def _ctx_text(pressure):
    text = "  context: {}% (handoff at {}%".format(pressure["pct"], pressure["threshold"])
    if pressure["source"] != "configured":
        text += ", {}".format(pressure["source"])
    text += ")"
    if pressure["high"]:
        return text + " → run guild handoff"
    return text


def _resume_command(ctx, party_row):
    if party_row["state"] != "awaiting-leader":
        return None
    leader = ctx.conn.execute(
        "SELECT cwd, permission_mode FROM leaders WHERE party = ? AND generation = ?",
        (party_row["name"], party_row["generation"]),
    ).fetchone()
    command = resume.fresh_command(
        party_row["name"],
        party_row["generation"] + 1,
        None,
        None if leader is None else leader["permission_mode"],
        resume.RESUME_PROMPT,
    )
    if leader is None or leader["cwd"] is None:
        return command
    return "cd {} && {}".format(shlex.quote(leader["cwd"]), command)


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


def _party_caps(ctx, party_row, project_config):
    if project_config is None:
        return None
    status = work_queue.cap_status(ctx.conn, ctx.projects_dir, party_row["name"], party_row["project"])
    return {"open": status["party_open"], "cap": status["party_cap"], "wait": status["party_wait"]}


def _party_cap_lines(painter, caps):
    lines = []
    if caps is None:
        return lines
    if caps["cap"] is not None:
        lines.append(painter.paint("  open PRs: {}/{}".format(caps["open"], caps["cap"]), "dim"))
    if caps["wait"] is not None:
        lines.append(painter.paint("  {}".format(caps["wait"]), "yellow"))
    return lines


def _project_models(ctx, party_rows, projects_by_name):
    models = []
    seen = set()
    for party_row in party_rows:
        project = party_row["project"]
        if project is None or project in seen or project not in projects_by_name:
            continue
        seen.add(project)
        caps = work_queue.cap_status(ctx.conn, ctx.projects_dir, party_row["name"], project)
        models.append(project_status.project_model(ctx, project, caps))
    return sorted(models, key=lambda model: model["name"])


def _project_lines(ctx, painter, party_rows, projects_by_name):
    lines = []
    for model in _project_models(ctx, party_rows, projects_by_name):
        lines.append("{} {}".format(painter.paint("━━", "cyan"), painter.paint("project " + model["name"], "bold")))
        lines.extend(project_status.project_lines(model))
        lines.append("")
    return lines


def _fetched_label(ctx, fetched_at):
    if fetched_at is None:
        return "never fetched"
    return "fetched {} ago".format(timeutil.age_label(ctx.now, fetched_at))


def _drift_text(entry):
    if not entry["behind"] and not entry["ahead"]:
        return "up to date"
    parts = ["{} behind".format(entry["behind"])]
    if entry["ahead"]:
        parts.append("{} ahead".format(entry["ahead"]))
    return ", ".join(parts)


def _drift_line(ctx, entry, paused):
    if paused:
        return "{}: paused".format(entry["repo"])
    if entry["base"] is None:
        return "{}: {}".format(entry["repo"], entry["error"])
    if entry["error"] is not None:
        return "{} {}: {}".format(entry["repo"], entry["base"], entry["error"])
    return "{} {}: {} ({})".format(
        entry["repo"], entry["base"], _drift_text(entry), _fetched_label(ctx, entry["fetched_at"])
    )


def _bases_model(ctx, projects):
    paused = base_pause_commands.paused_repos(ctx.conn)
    return [
        {
            "repo": entry["repo"],
            "base": entry["base"],
            "behind": entry["behind"],
            "ahead": entry["ahead"],
            "paused": entry["repo"] in paused,
            "warn": entry["repo"] not in paused and (entry["error"] is not None or entry["behind"] > 0),
            "text": _drift_line(ctx, entry, entry["repo"] in paused),
        }
        for project in projects
        for entry in localbase.base_drift(project)
    ]


def _bases_projects(projects_by_name, party_rows, party_filter, raid_filter):
    if party_filter is None and raid_filter is None:
        return [projects_by_name[name] for name in sorted(projects_by_name)]
    names = sorted({row["project"] for row in party_rows if row["project"] in projects_by_name})
    return [projects_by_name[name] for name in names]


def _bases_lines(ctx, projects):
    lines = [model["text"] for model in _bases_model(ctx, projects)]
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
    dates = _row_dates(row)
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


def _party_section(ctx, repo_clones, painter, party_row, project_config):
    lines = [
        "{} {}  {}".format(
            painter.paint("━━", "cyan"),
            painter.paint("★ " * bool(party_row["starred"]) + party_row["name"], "bold"),
            painter.paint(_leader_label(ctx, party_row), "dim"),
        )
    ]
    dates = _party_dates(ctx.conn, party_row)
    if dates is not None:
        lines.append(painter.paint("  " + dates, "dim"))
    if party_row["reason"]:
        lines.extend(painter.wrap("reason: {}".format(sanitize.strip_control_sequences(party_row["reason"])), "  "))
    lines.extend(_party_goal_lines(painter, party_row))
    status = party_status.derive(ctx, party_row)
    lines.append(
        painter.paint(
            "  status: {}".format(party_status.label_with_detail(ctx, status)), _STATUS_STYLES[status["status"]]
        )
    )
    if _party_stopped_without_report(ctx, party_row):
        lines.append(painter.paint("  " + STOPPED_WITHOUT_REPORT, "red"))
    waits = party_waits.for_party(ctx, party_row)
    if waits:
        lines.append(painter.paint("  waits on: {}".format("; ".join(wait["label"] for wait in waits)), "yellow"))
    lines.append(_remaining_line(painter, party_progress.remaining(ctx.conn, party_row["name"])))
    order = party_progress.quest_order(ctx.conn, party_row["name"])
    if order is not None:
        lines.append(painter.paint("  " + party_progress.quest_order_text(order), "dim"))
    lines.extend(_party_cap_lines(painter, _party_caps(ctx, party_row, project_config)))
    pressure = _ctx_model(ctx, party_row, project_config)
    if pressure is not None:
        lines.append(painter.paint(_ctx_text(pressure), "red" if pressure["high"] else "dim"))
    resume_command = _resume_command(ctx, party_row)
    if resume_command is not None:
        lines.append(painter.paint("  resume: {}".format(resume_command), "cyan"))
    next_ref = merge_queue_commands.next_to_merge(ctx.conn, {party_row["name"]})
    for text in merge_queue_commands.main_board_texts(ctx.conn, {party_row["name"]}):
        lines.append(painter.paint("  {}".format(text), "red"))
    if next_ref is not None:
        lines.append(painter.paint("  next to merge: {}".format(next_ref), "green"))
    pr_rows = _party_pr_rows(ctx.conn, party_row["name"])
    prs_by_task = _prs_by_task(pr_rows)
    quests = _active_quests(ctx.conn, party_row["name"])
    for quest_row in quests:
        lines.extend(_quest_lines(ctx, repo_clones, painter, quest_row, prs_by_task))
    orphan_prs = _orphan_pr_rows(ctx, quests, pr_rows)
    if orphan_prs:
        lines.append(painter.paint("  PRs outside active tasks", "dim"))
        for pr_row in orphan_prs:
            lines.extend(_pr_lines(ctx, repo_clones, painter, pr_row, "    "))
    claims = _party_claims(ctx, party_row["name"])
    if claims:
        claim_text = ", ".join(_claim_text(ctx, row) for row in claims)
        lines.append(painter.paint("  claims: {}".format(claim_text), "dim"))
    for idea in ideas.linked_ideas(ctx, party_row["name"]):
        lines.append(
            painter.paint("  ideas: #{} {}".format(idea["id"], sanitize.strip_control_sequences(idea["title"])), "dim")
        )
    for followup in _followup_models(ctx.conn, party_row["name"]):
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


def _party_stopped_without_report(ctx, party_row):
    return party_row["state"] == "active" and not party_status.has_live_leader(ctx, party_row)


def _adventurer_rows(conn):
    return conn.execute("SELECT * FROM adventurers WHERE state IN ('active', 'done') ORDER BY id DESC").fetchall()


def _adventurer_pr_rows(conn, adventurer_id):
    return conn.execute(
        pr_asks.PRS_WITH_ASK_SQL + " WHERE adventurer = ? ORDER BY repo ASC, number ASC", (adventurer_id,)
    ).fetchall()


def _adventurer_lines(ctx, repo_clones, painter):
    rows = _adventurer_rows(ctx.conn)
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
        for pr_row in _adventurer_pr_rows(ctx.conn, row["id"]):
            lines.extend(_pr_lines(ctx, repo_clones, painter, pr_row, "    "))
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


def _count_on_local_day(counts, iso_text):
    if iso_text is None:
        return
    day = timeutil.from_iso(iso_text).astimezone().date()
    if day in counts:
        counts[day] += 1


def _window_days(now):
    today = now.astimezone().date()
    return [today - timedelta(days=offset) for offset in range(_DAILY_TASK_DAYS - 1, -1, -1)]


def _session_event_days(event_rows, days):
    session_events = dict.fromkeys(days, 0)
    for row in event_rows:
        _count_on_local_day(session_events, row["ts"])
    return session_events


def _daily_tasks(conn, now, party_name):
    days = _window_days(now)
    created = dict.fromkeys(days, 0)
    done = dict.fromkeys(days, 0)
    rows = conn.execute(
        "SELECT t.state, t.created_at, t.updated_at FROM quest_tasks t JOIN quests q ON q.slug = t.quest"
        " WHERE q.party = ?",
        (party_name,),
    ).fetchall()
    for row in rows:
        _count_on_local_day(created, row["created_at"])
        if row["state"] == "done":
            _count_on_local_day(done, row["updated_at"])
    event_rows = conn.execute(
        "SELECT ts FROM events WHERE party = ? AND session_id IS NOT NULL AND ts >= ?",
        (party_name, timeutil.to_iso(now - timedelta(days=_DAILY_TASK_DAYS))),
    ).fetchall()
    session_events = _session_event_days(event_rows, days)
    start_day = _party_start_day(conn, party_name)
    return [
        {
            "day": day.isoformat(),
            "created": created[day],
            "done": done[day],
            "active": session_events[day] > 0,
            "existed": start_day is None or day >= start_day,
        }
        for day in days
    ]


def _guild_activity(ctx):
    days = _window_days(ctx.now)
    created = dict.fromkeys(days, 0)
    done_by_contributor = {}
    rows = ctx.conn.execute(
        "SELECT t.state, t.created_at, t.updated_at, q.party FROM quest_tasks t JOIN quests q ON q.slug = t.quest"
    ).fetchall()
    for row in rows:
        _count_on_local_day(created, row["created_at"])
        if row["state"] != "done":
            continue
        contributor = row["party"] if row["party"] is not None else _ADVENTURERS_CONTRIBUTOR
        counts = done_by_contributor.setdefault(contributor, dict.fromkeys(days, 0))
        _count_on_local_day(counts, row["updated_at"])
    event_rows = ctx.conn.execute(
        "SELECT ts FROM events WHERE session_id IS NOT NULL AND ts >= ?",
        (timeutil.to_iso(ctx.now - timedelta(days=_DAILY_TASK_DAYS)),),
    ).fetchall()
    session_events = _session_event_days(event_rows, days)
    contributors = [
        {"name": name, "done": [counts[day] for day in days]}
        for name, counts in done_by_contributor.items()
        if any(counts.values())
    ]
    contributors.sort(key=lambda contributor: (-sum(contributor["done"]), contributor["name"]))
    return {
        "days": [
            {
                "day": day.isoformat(),
                "created": created[day],
                "done": sum(counts[day] for counts in done_by_contributor.values()),
                "active": session_events[day] > 0,
                "existed": True,
            }
            for day in days
        ],
        "contributors": contributors,
    }


def _party_start_day(conn, party_name):
    started_at = conn.execute("SELECT MIN(started_at) FROM leaders WHERE party = ?", (party_name,)).fetchone()[0]
    if started_at is None:
        return None
    return timeutil.from_iso(started_at).astimezone().date()


def _summed_daily_tasks(ctx, party_rows):
    per_party = [_daily_tasks(ctx.conn, ctx.now, row["name"]) for row in party_rows]
    if not per_party:
        return []
    return [
        {
            "day": entries[0]["day"],
            "created": sum(entry["created"] for entry in entries),
            "done": sum(entry["done"] for entry in entries),
            "active": any(entry["active"] for entry in entries),
            "existed": any(entry["existed"] for entry in entries),
        }
        for entries in zip(*per_party, strict=True)
    ]


def _daily_cell(day, key):
    if not day["existed"]:
        return "x"
    if not day["active"] and day[key] == 0:
        return "-"
    return day[key]


def _daily_task_lines(painter, title, days):
    if not days:
        return []
    cells = [day["day"][8:] for day in days]
    return [
        painter.paint("{} · last {} days".format(title, len(days)), "bold"),
        "  {:<8}".format("day") + " ".join("{:>3}".format(cell) for cell in cells),
        "  {:<8}".format("created") + " ".join("{:>3}".format(_daily_cell(day, "created")) for day in days),
        "  {:<8}".format("done") + " ".join("{:>3}".format(_daily_cell(day, "done")) for day in days),
        painter.paint(
            "  x party did not exist yet · - no session event that day; a session idle across midnight also shows -",
            "dim",
        ),
        "",
    ]


def _guild_activity_lines(ctx, painter):
    activity = _guild_activity(ctx)
    lines = _daily_task_lines(painter, "GUILD TASKS PER DAY", activity["days"])
    if not lines:
        return lines
    footer = lines.pop()
    if activity["contributors"]:
        lines.append("  done by party")
    for contributor in activity["contributors"]:
        cells = " ".join("{:>3}".format(n) for n in contributor["done"])
        lines.append("  {:<8}{}  {}".format("", cells, contributor["name"]))
    lines.append(footer)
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


def _solo_ready_model(entry):
    return {
        "ref": entry["ref"],
        "title": entry["title"],
        "url": entry["url"],
        "party": None,
        "from": entry["name"],
        "scope": None,
        "scopes": [],
        "review_first": False,
        "checks": "",
        "notes": [],
    }


def _live_scopes(ctx):
    party_rows = ctx.conn.execute("SELECT name FROM parties WHERE state != 'closed'").fetchall()
    return merge_queue_commands.board_scopes(ctx.conn, ctx.now, {row["name"] for row in party_rows})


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


def render_board(ctx, party_filter, raid_filter, color, width):
    painter = _Painter(color, width)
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
        lines.extend(_daily_task_lines(painter, "TASKS PER DAY", _summed_daily_tasks(ctx, party_rows)))
    else:
        lines.extend(_guild_activity_lines(ctx, painter))
    lines.extend(render_asks(ctx, party_names, color, width, False))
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
    for party_row in sorted(party_rows, key=lambda row: not row["starred"]):
        lines.extend(_party_section(ctx, repo_clones, painter, party_row, projects_by_name.get(party_row["project"])))
    return lines


def _optional_text(value):
    if not value:
        return None
    return sanitize.strip_control_sequences(value)


def _pr_model(ctx, repo_clones, pr_row, project_config):
    card = _optional_text(pr_row["card"])
    return {
        "repo": pr_row["repo"],
        "number": pr_row["number"],
        "lifecycle": pr_row["lifecycle"],
        "needs_ask_answer": pr_asks.needs_answer(pr_row),
        "ask_id": pr_row["open_ask_id"],
        "needs_human_pr_review": bool(pr_row["needs_human_pr_review"]),
        "fixes_main": bool(pr_row["fixes_main"]),
        "fixes_flaky": bool(pr_row["fixes_flaky"]),
        "blocked_external": _optional_text(pr_row["blocked_external"]),
        "party": pr_row["party"],
        "checks_failing": pr_row["checks_failing"] or 0,
        "checks_passing": pr_row["checks_passing"] or 0,
        "checks_pending": pr_row["checks_pending"] or 0,
        "what": sanitize.strip_control_sequences(pr_row["what"]),
        "waits": _optional_text(_visible_waits(pr_row)),
        "branch": _optional_text(pr_row["branch"]),
        "base_branch": _optional_text(pr_row["base_branch"]),
        "behind": _behind_label(repo_clones, pr_row),
        "review_reasons": merge_queue.review_reasons(
            pr_row["mergeable"], pr_row["review_decision"], pr_row["unresolved_threads"], pr_row["merge_state"]
        ),
        "card": card,
        "card_url": links.card_url(project_config, card),
        "dates": timeutil.dates_label(pr_row["tracked_at"], pr_row["last_activity_at"]),
        "url": links.pr_url(pr_row["repo"], pr_row["number"]),
    }


def _task_card_key(conn, project, epic, tid):
    if project is None or epic is None:
        return None
    row = conn.execute(
        "SELECT jira_key FROM tasks WHERE project = ? AND epic = ? AND tid = ?",
        (project, epic, tid),
    ).fetchone()
    if row is None:
        return None
    return row["jira_key"]


def _share_model(row):
    return {"text": ask_share.text(row), "html": ask_share.html(row)}


def _ask_model(conn, row):
    ref_list = json.loads(row["refs"])
    return {
        "id": row["id"],
        "party": row["party"],
        "question": sanitize.strip_control_sequences(row["question"]),
        "context": sanitize.strip_control_sequences(row["context"]),
        "options": json.loads(row["options"]),
        "recommend": _optional_text(row["recommend"]),
        "refs": ref_list,
        "blocked": _blocked_ref_count(conn, ref_list),
        "total_refs": len(ref_list),
        "created_at": row["created_at"],
        "state": row["state"],
        "answer": _optional_text(row["answer"]),
        "answered_at": row["answered_at"],
        "dates": _ask_dates(row),
        "share": _share_model(row),
    }


def _notice_model(ctx, row):
    return {
        "id": row["id"],
        "party": row["party"],
        "author": identity.notice_author(row["party"], bool(row["unbound"]), bool(row["system"])),
        "scope": row["scope"],
        "text": sanitize.strip_control_sequences(row["text"]),
        "issued_at": row["created_at"],
        "issued": timeutil.issued_label(row["created_at"]),
        "expires_at": row["expires_at"],
        "time_left": timeutil.time_left_label(ctx.now, row["expires_at"]),
        "seen": not notice_commands.is_new(row),
        "flagged": _notice_flagged(row),
    }


def _idea_model(ctx, row):
    return {
        "id": row["id"],
        "title": sanitize.strip_control_sequences(row["title"]),
        "description": sanitize.strip_control_sequences(row["description"]),
        "requester": row["requester"],
        "deadline": row["deadline"],
        "project": row["project"],
        "exported_to": row["exported_to"],
        "dates": timeutil.dates_label(row["created_at"], row["updated_at"]),
        "overdue": idea_commands.is_overdue(ctx.now, row["deadline"]),
        "parties": [
            {"name": party["name"], "state": party["state"], "has_prs": bool(party["has_prs"])}
            for party in idea_commands.linked_parties(ctx, row["id"])
        ],
        "adventurers": [
            {"id": adventurer["id"], "state": adventurer["state"], "has_prs": bool(adventurer["has_prs"])}
            for adventurer in idea_commands.linked_adventurers(ctx, row["id"])
        ],
    }


def _adventurer_model(ctx, repo_clones, row, live_ids, projects_by_name):
    project_config = projects_by_name.get(row["project"])
    return {
        "id": row["id"],
        "project": row["project"],
        "job": sanitize.strip_control_sequences(row["job"]),
        "task": row["task"],
        "state": row["state"],
        "pending": _optional_text(row["pending"]),
        "reason": _optional_text(row["reason"]),
        "dates": timeutil.dates_label(row["started_at"], row["done_at"]),
        "live": row["session_id"] in live_ids,
        "stopped_without_report": session_info.adventurer_stopped(row, live_ids),
        "revivable": session_info.adventurer_revivable(row, live_ids),
        "ideas": [
            {"id": idea["id"], "title": sanitize.strip_control_sequences(idea["title"])}
            for idea in ideas.linked_ideas_for_adventurer(ctx, row["id"])
        ],
        "prs": [
            _pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in _adventurer_pr_rows(ctx.conn, row["id"])
        ],
    }


def _memory_item_model(item):
    return {
        "id": item["id"],
        "party": item["party"],
        "text": item["text"],
        "flagged": memory_commands.flagged(item["text"]),
    }


def _task_model(ctx, repo_clones, project, epic, task_row, task_prs, project_config):
    key = _task_card_key(ctx.conn, project, epic, task_row["tid"])
    return {
        "tid": task_row["tid"],
        "title": sanitize.strip_control_sequences(task_row["title"]),
        "state": task_row["state"],
        "no_sdd": bool(task_row["no_sdd"]),
        "dates": _row_dates(task_row),
        "summary": _optional_text(task_row["summary"]),
        "blocked_reason": _optional_text(task_row["blocked_reason"]),
        "card_url": links.card_url(project_config, key),
        "prs": [_pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in task_prs],
    }


def _move_targets(conn, quest_row):
    rows = conn.execute(
        "SELECT slug, party FROM quests WHERE state = 'active' AND project = ? AND slug != ?"
        " AND epic IS ? ORDER BY slug ASC",
        (quest_row["project"], quest_row["slug"], quest_row["epic"]),
    ).fetchall()
    return [{"slug": row["slug"], "open": row["party"] is None} for row in rows]


def _discarded_models(conn, quest_slug):
    rows = conn.execute(
        "SELECT tid, title, discarded_reason, discarded_by, discarded_at FROM quest_tasks"
        " WHERE quest = ? AND state = 'discarded' ORDER BY tid ASC",
        (quest_slug,),
    ).fetchall()
    return [
        {
            "tid": row["tid"],
            "title": sanitize.strip_control_sequences(row["title"]),
            "reason": sanitize.strip_control_sequences(row["discarded_reason"]),
            "by": row["discarded_by"],
            "at": row["discarded_at"],
        }
        for row in rows
    ]


def _quest_model(ctx, repo_clones, project, quest_row, prs_by_task, project_config, sibling_slugs):
    task_rows = _open_task_rows(ctx.conn, quest_row["slug"])
    tasks = [
        _task_model(
            ctx,
            repo_clones,
            project,
            quest_row["epic"],
            task_row,
            prs_by_task.get((quest_row["slug"], task_row["tid"]), []),
            project_config,
        )
        for task_row in task_rows
    ]
    return {
        "slug": quest_row["slug"],
        "title": sanitize.strip_control_sequences(quest_row["title"]),
        "dates": _row_dates(quest_row),
        "move_targets": _move_targets(ctx.conn, quest_row),
        "close_blockers": _close_blockers(ctx, quest_row),
        "releasable": not quest_commands.release_blockers(ctx, quest_row),
        "after": quest_row["after"],
        "order_options": [slug for slug in sibling_slugs if slug != quest_row["slug"]],
        "tasks": tasks,
        "discarded": _discarded_models(ctx.conn, quest_row["slug"]),
    }


def _status_model(ctx, party_row):
    status = party_status.derive(ctx, party_row)
    detail = status["detail"]
    return {
        "name": status["status"],
        "since": status["since"],
        "detail": _optional_text(detail),
        "label": party_status.label(ctx, status),
    }


def _blocked_model(ctx, row):
    status = {"status": "waiting-permission", "since": row["since"], "detail": row["detail"]}
    return {
        "party": row["party"],
        "wait": "permission",
        "since": row["since"],
        "detail": _optional_text(row["detail"]),
        "label": party_status.label(ctx, status),
    }


def _party_drift_model(ctx, party_row):
    findings = drift_commands.party_findings(ctx.conn, party_row["project"], party_row["name"])
    return {
        "findings": findings[: brief_commands.DRIFT_BRIEF_CAP],
        "more": max(0, len(findings) - brief_commands.DRIFT_BRIEF_CAP),
    }


def _party_model(ctx, repo_clones, party_row, project_config):
    pr_rows = _party_pr_rows(ctx.conn, party_row["name"])
    prs_by_task = _prs_by_task(pr_rows)
    quests = _active_quests(ctx.conn, party_row["name"])
    quest_models = [
        _quest_model(
            ctx,
            repo_clones,
            party_row["project"],
            quest_row,
            prs_by_task,
            project_config,
            [row["slug"] for row in quests],
        )
        for quest_row in quests
    ]
    orphan_prs = _orphan_pr_rows(ctx, quests, pr_rows)
    claims = _party_claims(ctx, party_row["name"])
    raids = raid_members.member_raids(ctx.conn, ctx.now, party_row["name"])
    return {
        "name": party_row["name"],
        "state": party_row["state"],
        "generation": party_row["generation"],
        "reason": _optional_text(party_row["reason"]),
        "goal": _optional_text(party_row["goal"]),
        "done_when": _optional_text(party_row["done_when"]),
        "parked": _optional_text(party_row["parked"]),
        "starred": bool(party_row["starred"]),
        "from_adventurer": party_row["from_adventurer"],
        "dates": _party_dates(ctx.conn, party_row),
        "status": _status_model(ctx, party_row),
        "remaining": party_progress.remaining(ctx.conn, party_row["name"]),
        "quest_order": party_progress.quest_order(ctx.conn, party_row["name"]),
        "waits": party_waits.for_party(ctx, party_row),
        "drift": _party_drift_model(ctx, party_row),
        "ctx": _ctx_model(ctx, party_row, project_config),
        "caps": _party_caps(ctx, party_row, project_config),
        "resume_command": _resume_command(ctx, party_row),
        "leader_session_name": _leader_session_name(ctx.conn, party_row["name"]),
        "leader_session_id": party_row["leader_session_id"],
        "has_live_leader": party_status.has_live_leader(ctx, party_row),
        "revivable": party_status.revivable(ctx, party_row),
        "stopped_without_report": _party_stopped_without_report(ctx, party_row),
        "quests": quest_models,
        "ideas": [
            {"id": row["id"], "title": sanitize.strip_control_sequences(row["title"])}
            for row in ideas.linked_ideas(ctx, party_row["name"])
        ],
        "followups": _followup_models(ctx.conn, party_row["name"]),
        "prs": [_pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in orphan_prs],
        "raids": [
            {
                "raid": row["raid"],
                "expires_at": row["expires_at"],
                "paused": raid_commands.is_paused(ctx.conn, row["raid"]),
            }
            for row in raids
        ],
        "claims": [{"area": row["area"], "expires_at": row["expires_at"], "dates": _row_dates(row)} for row in claims],
        "daily_tasks": _daily_tasks(ctx.conn, ctx.now, party_row["name"]),
        "blocked_groups": party_progress.blocked_groups(ctx.conn, party_row["name"]),
    }


def _raid_model(conn, raid_name, members):
    return {
        "name": raid_name,
        "members": [row["party"] for row in members],
        "paused": raid_commands.is_paused(conn, raid_name),
    }


def _raid_models(conn, now):
    grouped = raid_commands.active_raids_grouped(conn, now)
    return [_raid_model(conn, raid_name, grouped[raid_name]) for raid_name in sorted(grouped)]


def _realm_model():
    if not clientconfig.exists():
        return None
    inbox = realm_commands.cached_inbox()
    try:
        return dict(realm_commands.cached_status_model(), inbox=inbox)
    except GuildError:
        return {"fetched_at": None, "realm": None, "guilds": [], "dropped": 0, "inbox": inbox}


def board_model(ctx):
    party_rows = ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed' ORDER BY name ASC").fetchall()
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    dungeon_models = dungeon_tree.cached_models(ctx.conn, projects_by_name)
    repo_clones = localbase.repo_clones(projects_by_name.values())
    ask_rows = _sorted_open_asks(ctx.conn, None)
    notice_rows = notices.active_notices(ctx.conn, ctx.now)
    project_names = sorted({row["project"] for row in party_rows if row["project"] is not None})
    live_party_names = {row["name"] for row in party_rows}
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    scopes = merge_queue_commands.board_scopes(ctx.conn, ctx.now, live_party_names)
    ready_for_you = merge_queue_commands.ready_for_you(ctx.conn, ctx.projects_dir, scopes) + [
        _solo_ready_model(entry) for entry in solo_players.ready_to_merge(ctx.conn, projects_by_name)
    ]
    return {
        "generated_at": timeutil.to_iso(ctx.now),
        "asks": [_ask_model(ctx.conn, row) for row in ask_rows],
        "notices": [_notice_model(ctx, row) for row in notice_rows],
        "new_notice_count": notice_commands.count_new(notice_rows),
        "ideas": [_idea_model(ctx, row) for row in idea_commands.sorted_rows(ctx, None, False)],
        "exported_ideas": [_idea_model(ctx, row) for row in idea_commands.sorted_rows(ctx, None, True)],
        "adventurers": [
            _adventurer_model(ctx, repo_clones, row, live_ids, projects_by_name) for row in _adventurer_rows(ctx.conn)
        ],
        "health_jobs": health_jobs.models(ctx, projects_by_name),
        "solo_players": solo_players.models(ctx.conn, ctx.now, projects_by_name, live_ids),
        "solo_channel": solo_channel.latest(ctx.conn, projects_by_name, None, solo_channel.BOARD_LIMIT),
        "memory": [
            _memory_item_model(item) for item in memory_commands.all_items(None) if item["party"] in live_party_names
        ],
        "guild_activity": _guild_activity(ctx),
        "parties": [
            _party_model(ctx, repo_clones, party_row, projects_by_name.get(party_row["project"]))
            for party_row in party_rows
        ],
        "blocked": [_blocked_model(ctx, row) for row in session_status.blocked_rows(ctx.conn, None)],
        "drift": [drift_commands.board_findings(ctx, project_name) for project_name in project_names],
        "raids": _raid_models(ctx.conn, ctx.now),
        "merge_queues": merge_queue_commands.board_models(ctx.projects_dir, ctx.now, scopes),
        "ready_for_you": ready_for_you,
        "ready_for_review": merge_queue_commands.ready_for_review(
            ctx.conn, ctx.projects_dir, {item["ref"] for item in ready_for_you}
        ),
        "solo_pending": solo_players.needs_human(ctx.conn, ctx.now, projects_by_name, live_ids),
        "projects": _project_models(ctx, party_rows, projects_by_name),
        "bases": _bases_model(ctx, [projects_by_name[name] for name in sorted(projects_by_name)]),
        "project_names": sorted(projects_by_name),
        "quest_boards": quest_board.models(ctx, projects_by_name),
        "dungeons": dungeon_models["dungeons"],
        "dungeon_suggestions": dungeon_models["suggestions"],
        "realm": _realm_model(),
        "guild_name": config.load_global(paths.global_config_path()).get("name"),
        "version": version.describe(version.REPO_ROOT),
    }
