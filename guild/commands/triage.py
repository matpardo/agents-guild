from guild import triage
from guild.commands import party_recap as party_recap_commands
from guild.errors import GuildError

_SECTIONS = (
    ("parties", "parties"),
    ("quests", "quests"),
    ("ideas", "ideas"),
    ("adventurers", "done adventurers"),
    ("asks", "asks"),
)


def model(ctx, days):
    party_rows = ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed' ORDER BY name ASC").fetchall()
    idle_parties = [
        (row, party_recap_commands.idle_since(ctx, row), party_recap_commands.idle_label(ctx, row))
        for row in party_rows
    ]
    return triage.build(ctx, days, idle_parties)


def _row_command(row):
    if "close_command" not in row:
        return row["command"]
    return "{} | {}".format(row["command"], row["close_command"])


def _section_lines(title, rows):
    label_width = max(len(row["label"]) for row in rows)
    age_width = max(len(row["age"]) for row in rows)
    lines = ["{} ({}):".format(title, len(rows))]
    lines.extend(
        "  {}  {}  {}".format(row["label"].ljust(label_width), row["age"].ljust(age_width), _row_command(row))
        for row in rows
    )
    return lines


def render(triage_model):
    days = triage_model["days"]
    sections = [(title, triage_model[key]) for key, title in _SECTIONS if triage_model[key]]
    if not sections:
        return "triage: nothing idle for {} days".format(days)
    lines = ["triage: idle {}+ days".format(days)]
    for title, rows in sections:
        lines.extend(_section_lines(title, rows))
    return "\n".join(lines)


def run(ctx, days):
    if days < 1:
        raise GuildError("--days must be at least 1", 1)
    return render(model(ctx, days))
