import json

from guild import ask_legibility, config, party_status, session_info, session_status, solo_players
from guild.commands import board, board_style


def _ask_text_lines(painter, text, plain_style):
    styles = (plain_style, lambda inner: painter.paint(inner, "bold")) if painter.color else None
    return ask_legibility.ask_text_lines(text, "       ", max(painter.width, 40), styles)


def _ask_detail_lines(painter, conn, row):
    ref_list = json.loads(row["refs"])
    blocked_count = board.blocked_ref_count(conn, ref_list)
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
    lines.append(painter.paint("     " + board.ask_dates(row), "dim"))
    lines.append(painter.paint('     → guild answer {} "..."'.format(row["id"]), "dim"))
    lines.append("")
    return lines


def _ask_summary_lines(painter, conn, row):
    ref_list = json.loads(row["refs"])
    blocked_count = board.blocked_ref_count(conn, ref_list)
    option_list = json.loads(row["options"])
    options_text = "  [{}]".format(" | ".join(option_list)) if option_list else ""
    blocks_text = "  · blocks {}".format(blocked_count) if blocked_count > 0 else ""
    wrapped = painter.wrap("{} · {}{}{}".format(row["party"], row["question"], options_text, blocks_text), "      ")
    first = "  {} {}".format(painter.paint("#{}".format(row["id"]), "red"), wrapped[0].strip())
    return [first] + wrapped[1:] + [painter.paint("      " + board.ask_dates(row), "dim")]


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
        pressure = board.ctx_model(ctx, party_row, projects_by_name.get(party_row["project"]))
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
    painter = board_style.Painter(color, width)
    rows = board.sorted_open_asks(ctx.conn, party_names)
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
    return lines + [painter.paint("     " + board.ask_dates(row), "dim")]


def render_all_asks(ctx, party, since_cutoff, color, width):
    painter = board_style.Painter(color, width)
    board.check_party_known(ctx.conn, party)
    rows = board.all_ask_rows(ctx.conn, party, since_cutoff)
    if not rows:
        return [painter.paint("ASKS · nothing", "green"), ""]
    lines = [painter.paint(_all_asks_heading(rows), "bold")]
    for row in rows:
        lines.extend(_all_ask_lines(painter, row))
    lines.append("")
    return lines


def render_answered_asks(ctx, party, since_cutoff, page, color, width):
    painter = board_style.Painter(color, width)
    page_rows, total, page_count = board.answered_page(ctx.conn, party, since_cutoff, page)
    if total == 0:
        return [painter.paint("ANSWERED · nothing", "green"), ""]
    lines = [painter.paint("ANSWERED · {} · page {}/{}".format(total, page, page_count), "bold")]
    for row in page_rows:
        lines.extend(_all_ask_lines(painter, row))
    if page < page_count:
        lines.append(painter.paint("  → guild asks --answered --page {}".format(page + 1), "dim"))
    lines.append("")
    return lines
