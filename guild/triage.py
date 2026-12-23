from datetime import timedelta

from guild import sanitize, timeutil

TRIAGE_DAYS = 14


def _older(now, since_iso, days):
    if since_iso is None:
        return False
    return now - timeutil.from_iso(since_iso) >= timedelta(days=days)


def _title(text):
    return sanitize.collapse_to_single_line(sanitize.strip_control_sequences(text))


def _row(kind, ident, label, since, age, command, **fields):
    return dict(
        {"key": "{}:{}".format(kind, ident), "label": label, "age": age, "since": since, "command": command}, **fields
    )


def _oldest_first(rows):
    return sorted(rows, key=lambda row: row["since"])


def _parties(now, days, idle_parties):
    return _oldest_first(
        _row(
            "party",
            party_row["name"],
            party_row["name"],
            since,
            "{} ago".format(label),
            "guild revive --party {}".format(party_row["name"]),
            name=party_row["name"],
            state=party_row["state"],
            starred=bool(party_row["starred"]),
            close_command='guild party close {} --pending "<text>"'.format(party_row["name"]),
        )
        for party_row, since, label in idle_parties
        if _older(now, since, days)
    )


def _quests(ctx, days):
    rows = ctx.conn.execute(
        "SELECT slug, COALESCE(updated_at, created_at) AS since FROM quests WHERE party IS NULL AND state = 'active'"
    ).fetchall()
    return _oldest_first(
        _row(
            "quest",
            row["slug"],
            row["slug"],
            row["since"],
            "untouched {}".format(timeutil.age_label(ctx.now, row["since"])),
            "guild quest take {}".format(row["slug"]),
            slug=row["slug"],
        )
        for row in rows
        if _older(ctx.now, row["since"], days)
    )


def _ideas(ctx, days):
    rows = ctx.conn.execute(
        "SELECT id, title, updated_at FROM ideas WHERE exported_to IS NULL"
        " AND NOT EXISTS (SELECT 1 FROM idea_links WHERE idea_links.idea_id = ideas.id)"
        " AND NOT EXISTS (SELECT 1 FROM idea_adventurer_links WHERE idea_adventurer_links.idea_id = ideas.id)"
    ).fetchall()
    return _oldest_first(
        _row(
            "idea",
            row["id"],
            "#{} {}".format(row["id"], _title(row["title"])),
            row["updated_at"],
            "idle {}".format(timeutil.age_label(ctx.now, row["updated_at"])),
            "guild idea delete {}".format(row["id"]),
            id=row["id"],
        )
        for row in rows
        if _older(ctx.now, row["updated_at"], days)
    )


def _adventurers(ctx, days):
    rows = ctx.conn.execute("SELECT id, job, done_at FROM adventurers WHERE state = 'done'").fetchall()
    return _oldest_first(
        _row(
            "adventurer",
            row["id"],
            "{} {}".format(row["id"], _title(row["job"])),
            row["done_at"],
            "done {} ago".format(timeutil.age_label(ctx.now, row["done_at"])),
            "guild adventurer dismiss {}".format(row["id"]),
            id=row["id"],
        )
        for row in rows
        if _older(ctx.now, row["done_at"], days)
    )


def _asks(ctx, days):
    rows = ctx.conn.execute("SELECT id, question, created_at FROM asks WHERE state = 'open'").fetchall()
    return _oldest_first(
        _row(
            "ask",
            row["id"],
            "#{} {}".format(row["id"], _title(row["question"])),
            row["created_at"],
            "open {}".format(timeutil.age_label(ctx.now, row["created_at"])),
            "guild asks {}".format(row["id"]),
            id=row["id"],
        )
        for row in rows
        if _older(ctx.now, row["created_at"], days)
    )


def build(ctx, days, idle_parties):
    return {
        "days": days,
        "parties": _parties(ctx.now, days, idle_parties),
        "quests": _quests(ctx, days),
        "ideas": _ideas(ctx, days),
        "adventurers": _adventurers(ctx, days),
        "asks": _asks(ctx, days),
    }
