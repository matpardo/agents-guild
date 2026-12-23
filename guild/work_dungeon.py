from guild import loot, party_progress


def _dungeons(conn, project, pieces):
    if not pieces:
        return []
    placeholders = ",".join("(?, ?)" for _ in pieces)
    params = [project] + [value for piece in pieces for value in piece]
    rows = conn.execute(
        "SELECT DISTINCT d.slug FROM dungeon_items i JOIN dungeons d ON d.slug = i.dungeon"
        " WHERE d.state != 'cleared' AND d.project = ? AND (i.kind, i.ref) IN (VALUES " + placeholders + ")"
        " ORDER BY d.slug",
        params,
    ).fetchall()
    return [row["slug"] for row in rows]


def _first_promised(conn, slug):
    for row in loot.list_rows(conn, "quest", slug, None):
        if row["state"] == "promised":
            return {"kind": row["kind"], "text": row["text"]}
    return None


def _party_quest_in_progress(conn, party):
    quests = conn.execute("SELECT slug FROM quests WHERE party = ? AND state = 'active'", (party,)).fetchall()
    order = party_progress.quest_order(conn, party)
    blocked = order["blocked"] if order is not None else []
    current = order["current"] if order is not None else None
    candidates = [row["slug"] for row in quests if row["slug"] not in blocked]
    if not candidates:
        return None
    working = {
        row["quest"] for row in conn.execute("SELECT DISTINCT quest FROM quest_tasks WHERE state = 'active'").fetchall()
    }
    return min(candidates, key=lambda slug: (slug not in working, slug != current, slug))


def for_party(conn, party):
    project = conn.execute("SELECT project FROM parties WHERE name = ?", (party,)).fetchone()["project"]
    pieces = []
    for quest in conn.execute("SELECT slug, epic FROM quests WHERE party = ? AND state = 'active'", (party,)):
        pieces.append(("quest", quest["slug"]))
        if quest["epic"] is not None:
            pieces.append(("epic", quest["epic"]))
        for task in conn.execute("SELECT tid FROM quest_tasks WHERE quest = ?", (quest["slug"],)):
            pieces.append(("task", "{}/{}".format(quest["slug"], task["tid"])))
    slug = _party_quest_in_progress(conn, party)
    return {
        "dungeons": _dungeons(conn, project, pieces),
        "loot": None if slug is None else _first_promised(conn, slug),
    }


def for_adventurer(conn, project, task):
    head = task.split("/", 1)[0]
    pieces = [("task", task), ("quest", head), ("epic", head)]
    quest = conn.execute("SELECT 1 FROM quests WHERE slug = ?", (head,)).fetchone()
    return {
        "dungeons": _dungeons(conn, project, pieces),
        "loot": None if quest is None else _first_promised(conn, head),
    }
