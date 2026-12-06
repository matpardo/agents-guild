from guild import pii
from guild.errors import GuildError

KINDS = ("unlocks", "removes", "delivers")
OWNER_KINDS = ("quest", "dungeon")
DUNGEON_STATES = ("promised", "dropped")


def parse_owner(text):
    owner_kind, separator, owner = text.partition(":")
    if separator == "" or owner_kind not in OWNER_KINDS or owner == "":
        raise GuildError("invalid loot owner '{}': expected quest:<slug> or dungeon:<slug>".format(text), 1)
    return owner_kind, owner


def parse_spec(spec):
    kind, separator, text = spec.partition(":")
    if separator == "":
        raise GuildError("invalid loot '{}': expected <kind>:<text>".format(spec), 1)
    return kind.strip(), text.strip()


def validate(projects_dir, project, kind, text):
    if kind not in KINDS:
        raise GuildError("invalid loot kind '{}': expected {}".format(kind, ", ".join(KINDS)), 1)
    if text == "":
        raise GuildError("loot text must not be empty", 1)
    patterns = pii.project_patterns(projects_dir, project)
    pii.validate_field(text, "loot text", pii.DUNGEON_TEXT_MAX_LENGTH, patterns)


def list_rows(conn, owner_kind, owner, project):
    clauses = ["loot.state != 'discarded'"]
    params = []
    if owner_kind is not None:
        clauses.append("loot.owner_kind = ? AND loot.owner = ?")
        params.extend((owner_kind, owner))
    if project is not None:
        clauses.append("loot.project = ?")
        params.append(project)
    rows = conn.execute(
        "SELECT loot.id, loot.owner_kind, loot.owner, loot.project, loot.kind, loot.text,"
        " CASE WHEN loot.owner_kind = 'quest' THEN"
        " CASE WHEN quests.state = 'done' THEN 'dropped' ELSE 'promised' END"
        " ELSE loot.state END AS state"
        " FROM loot LEFT JOIN quests ON loot.owner_kind = 'quest' AND quests.slug = loot.owner"
        " WHERE " + " AND ".join(clauses) + " ORDER BY loot.id",
        params,
    ).fetchall()
    return [dict(row) for row in rows]


def entries(conn, owner_kind, owner):
    return [
        {"id": row["id"], "kind": row["kind"], "text": row["text"], "state": row["state"]}
        for row in list_rows(conn, owner_kind, owner, None)
    ]


def counts(rows):
    result = {"dropped": 0, "promised": 0}
    for kind in KINDS:
        result[kind] = {"dropped": 0, "promised": 0}
    for row in rows:
        result[row["state"]] += 1
        result[row["kind"]][row["state"]] += 1
    return result


def fraction(rows):
    if not rows:
        return None
    dropped = sum(1 for row in rows if row["state"] == "dropped")
    return "{}/{}".format(dropped, len(rows))
