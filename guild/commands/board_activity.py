from datetime import timedelta

from guild import timeutil

_DAILY_TASK_DAYS = 15


_ADVENTURERS_CONTRIBUTOR = "(adventurers)"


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


def daily_tasks(conn, now, party_name):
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


def guild_activity(ctx):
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


def summed_daily_tasks(ctx, party_rows):
    per_party = [daily_tasks(ctx.conn, ctx.now, row["name"]) for row in party_rows]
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


def daily_task_lines(painter, title, days):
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


def guild_activity_lines(ctx, painter):
    activity = guild_activity(ctx)
    lines = daily_task_lines(painter, "GUILD TASKS PER DAY", activity["days"])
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
