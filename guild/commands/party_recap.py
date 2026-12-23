from guild import config, localbase, names, party_recap, party_status
from guild.errors import GuildError

_FINISHED_LIFECYCLES = ("merged", "closed")
_BEHIND_BASE = "behind base"


def _state_word(party_row):
    if party_row["parked"] is not None:
        return "parked"
    if party_row["state"] == "awaiting-leader":
        return "handed off"
    return "stopped"


def _cost_parts(repo_clones, pr_row):
    parts = party_recap.resume_cost_parts(pr_row)
    local = localbase.behind_label(repo_clones, pr_row)
    if local is None:
        return parts
    return [local, *[part for part in parts if not part.startswith(_BEHIND_BASE)]]


def _cost(ctx, repo_clones, party_name):
    rows = ctx.conn.execute("SELECT * FROM prs WHERE party = ? ORDER BY repo ASC, number ASC", (party_name,)).fetchall()
    cost = []
    for row in rows:
        if row["lifecycle"] in _FINISHED_LIFECYCLES:
            continue
        parts = _cost_parts(repo_clones, row)
        if parts:
            cost.append({"ref": "{}#{}".format(row["repo"], row["number"]), "parts": parts})
    return cost


def model(ctx, repo_clones, party_row):
    recap = party_recap.build(ctx, party_row)
    if recap is None:
        return None
    return dict(recap, state=_state_word(party_row), cost=_cost(ctx, repo_clones, party_row["name"]))


def _plural(count, noun):
    return "{} {}{}".format(count, noun, "" if count == 1 else "s")


def summary_line(recap):
    total = len(recap["lines"]) + recap["more"]
    text = "no changes since you left" if total == 0 else "{} since you left".format(_plural(total, "change"))
    if not recap["cost"]:
        return text
    return "{}, {} to unblock".format(text, _plural(len(recap["cost"]), "PR"))


def render(party_name, recap):
    lines = ["since you left {} ({}, {}):".format(party_name, recap["state"], recap["since_label"])]
    lines.extend("  {}".format(line) for line in recap["lines"])
    if not recap["lines"]:
        lines.append("  nothing changed")
    if recap["more"]:
        lines.append("  +{} more".format(recap["more"]))
    if not recap["cost"]:
        lines.append("resume cost: none")
        return "\n".join(lines)
    lines.append("resume cost:")
    lines.extend("  {}: {}".format(entry["ref"], ", ".join(entry["parts"])) for entry in recap["cost"])
    return "\n".join(lines)


def run(ctx, name):
    names.validate_name(name, "party name")
    party_row = ctx.conn.execute("SELECT * FROM parties WHERE name = ?", (name,)).fetchone()
    if party_row is None:
        raise GuildError("unknown party '{}'".format(name), 1)
    if party_row["state"] == "closed":
        raise GuildError("party '{}' is closed".format(name), 1)
    if party_status.has_live_leader(ctx, party_row):
        raise GuildError("party '{}' has a live session".format(name), 1)
    repo_clones = localbase.repo_clones(config.load_all_projects(ctx.projects_dir))
    recap = model(ctx, repo_clones, party_row)
    if recap is None:
        raise GuildError("party '{}' has no recorded activity".format(name), 1)
    return render(name, recap)
