import json
import os
from pathlib import Path

from guild import localbase
from guild.errors import GuildError

FORMAT = "guild-migration/1"
_MOVED_PARTY_STATES = ("active", "awaiting-leader")
_CLOSED_PR_LIFECYCLES = ("merged", "closed")
_NOTHING_PENDING = "none"
_CREATION_KINDS = {
    "party.started": ("party", ("party",)),
    "quest.added": ("quest", ("slug",)),
    "ask.created": ("ask", ("id",)),
    "idea.created": ("idea", ("id",)),
    "idea.imported": ("idea", ("id",)),
    "pr.tracked": ("pr", ("repo", "number")),
    "adventurer.started": ("adventurer", ("id",)),
    "dungeon.added": ("dungeon", ("slug",)),
    "loot.added": ("loot", ("id",)),
}
_PR_FIELDS = (
    "repo",
    "number",
    "party",
    "adventurer",
    "task_quest",
    "task_tid",
    "card",
    "what",
    "waits",
    "lifecycle",
    "branch",
    "base_branch",
    "title",
    "gh_state",
    "gh_draft",
    "needs_ask_answer",
    "needs_human_pr_review",
    "fixes_main",
    "fixes_flaky",
    "blocked_external",
    "seeded",
)


class _Creations:
    def __init__(self, conn):
        marks = ", ".join("?" * len(_CREATION_KINDS))
        query = f"SELECT id, kind, project, payload FROM events WHERE kind IN ({marks}) ORDER BY seq"
        self._events = {}
        for row in conn.execute(query, tuple(_CREATION_KINDS)):
            family, fields = _CREATION_KINDS[row["kind"]]
            payload = json.loads(row["payload"])
            self._events[(family, *(payload[field] for field in fields))] = (row["id"], row["project"])

    def uid(self, family, *key):
        return self._event(family, key)[0]

    def project(self, family, *key):
        return self._event(family, key)[1]

    def _event(self, family, key):
        found = self._events.get((family, *key))
        if found is None:
            name = " ".join(str(part) for part in key)
            raise GuildError(f"cannot export: no creation event for {family} {name}; try guild rebuild", 1)
        return found


def read(conn, clones, memory_of):
    creations = _Creations(conn)
    left_out = []
    parties = _parties(conn, creations, clones, memory_of)
    party_names = {party["name"] for party in parties}
    quests = _quests(conn, creations, party_names, left_out)
    dungeons = _dungeons(conn, creations)
    owners = {("quest", quest["slug"]) for quest in quests} | {("dungeon", item["slug"]) for item in dungeons}
    return {
        "last_seq": conn.execute("SELECT COALESCE(MAX(seq), 0) FROM events").fetchone()[0],
        "parties": parties,
        "quests": quests,
        "prs": _prs(conn, creations),
        "asks": _asks(conn, creations),
        "ideas": _ideas(conn, creations, party_names, left_out),
        "adventurers": _adventurers(conn, creations, left_out),
        "dungeons": dungeons,
        "loot": _loot(conn, creations, owners, left_out),
        "left_out": left_out,
    }


def _left_out(kind, ref, reason):
    return {"kind": kind, "ref": ref, "reason": reason}


def _parties(conn, creations, clones, memory_of):
    roots = _clone_roots(clones)
    marks = ", ".join("?" * len(_MOVED_PARTY_STATES))
    query = f"SELECT * FROM parties WHERE state IN ({marks}) ORDER BY name"
    return [_party(conn, creations, roots, memory_of, row) for row in conn.execute(query, _MOVED_PARTY_STATES)]


def _party(conn, creations, roots, memory_of, row):
    name = row["name"]
    leaders = conn.execute("SELECT * FROM leaders WHERE party = ? ORDER BY generation DESC", (name,)).fetchall()
    current = next((leader for leader in leaders if leader["generation"] == row["generation"]), None)
    cwd = None if current is None else current["cwd"]
    handoff = next((leader["handoff_path"] for leader in leaders if leader["handoff_path"]), None)
    return {
        "uid": creations.uid("party", name),
        "name": name,
        "project": row["project"],
        "state": row["state"],
        "goal": row["goal"],
        "done_when": row["done_when"],
        "reason": row["reason"],
        "generation": row["generation"],
        "starred": bool(row["starred"]),
        "parked": row["parked"],
        "cwd": cwd,
        "cwd_in_repo": _in_repo(roots, cwd),
        "permission_mode": None if current is None else current["permission_mode"],
        "next": next((leader["handoff_next"] for leader in leaders if leader["handoff_next"]), None),
        "handoff": None if handoff is None else os.path.basename(handoff),
        "memory": [{"seq": item["seq"], "text": item["text"]} for item in memory_of(name)],
    }


def _clone_roots(clones):
    roots = []
    for clone in clones:
        main = os.path.realpath(clone["path"])
        paths = [main, *(os.path.realpath(tree["path"]) for tree in localbase.worktrees(clone["path"]))]
        roots.extend((path, main, clone["repo"]) for path in paths)
    return sorted(roots, key=lambda root: len(root[0]), reverse=True)


def _in_repo(roots, cwd):
    if cwd is None:
        return None
    resolved = os.path.realpath(cwd)
    for root, main, repo in roots:
        if Path(resolved).is_relative_to(root):
            return {"repo": repo, "path": os.path.relpath(resolved, main)}
    return None


def _quests(conn, creations, party_names, left_out):
    tasks = {}
    for row in conn.execute("SELECT * FROM quest_tasks ORDER BY quest, tid"):
        tasks.setdefault(row["quest"], []).append(row)
    quests = []
    for row in conn.execute("SELECT * FROM quests ORDER BY slug"):
        slug = row["slug"]
        own_tasks = tasks.get(slug, [])
        unfinished = [task for task in own_tasks if task["state"] != "done"]
        moved = row["state"] == "active" and (row["party"] is None or row["party"] in party_names)
        if not moved:
            reason = "its party is closed" if row["state"] == "active" else "its quest is closed"
            left_out.extend(_left_out("task", f"{slug}/{task['tid']}", reason) for task in unfinished)
            if row["state"] == "active":
                left_out.append(_left_out("quest", slug, reason))
            continue
        left_out.extend(
            _left_out("task", f"{slug}/{task['tid']}", "discarded")
            for task in unfinished
            if task["state"] == "discarded"
        )
        quests.append(
            {
                "uid": creations.uid("quest", slug),
                "slug": slug,
                "project": row["project"],
                "party": row["party"],
                "epic": row["epic"],
                "title": row["title"],
                "after": row["after"],
                "left_by": row["left_by"],
                "tasks": [_task(task) for task in own_tasks if task["state"] != "discarded"],
            }
        )
    return quests


def _task(row):
    return {
        "tid": row["tid"],
        "title": row["title"],
        "state": row["state"],
        "summary": row["summary"],
        "blocked_reason": row["blocked_reason"],
        "no_sdd": bool(row["no_sdd"]),
    }


def _prs(conn, creations):
    marks = ", ".join("?" * len(_CLOSED_PR_LIFECYCLES))
    query = f"SELECT * FROM prs WHERE lifecycle NOT IN ({marks}) ORDER BY repo, number"
    return [
        {
            "uid": creations.uid("pr", row["repo"], row["number"]),
            "project": creations.project("pr", row["repo"], row["number"]),
            **{field: row[field] for field in _PR_FIELDS},
        }
        for row in conn.execute(query, _CLOSED_PR_LIFECYCLES)
    ]


def _asks(conn, creations):
    return [
        {
            "uid": creations.uid("ask", row["id"]),
            "id": row["id"],
            "project": creations.project("ask", row["id"]),
            "party": row["party"],
            "question": row["question"],
            "context": row["context"],
            "refs": json.loads(row["refs"]),
            "options": json.loads(row["options"]),
            "recommend": row["recommend"],
            "created_at": row["created_at"],
        }
        for row in conn.execute("SELECT * FROM asks WHERE state = 'open' ORDER BY id")
    ]


def _ideas(conn, creations, party_names, left_out):
    ideas = []
    for row in conn.execute("SELECT * FROM ideas ORDER BY id"):
        if row["exported_to"] is not None:
            left_out.append(_left_out("idea", str(row["id"]), f"already exported to {row['exported_to']}"))
            continue
        links = conn.execute("SELECT party FROM idea_links WHERE idea_id = ? ORDER BY party", (row["id"],))
        adventurers = conn.execute(
            "SELECT adventurer FROM idea_adventurer_links WHERE idea_id = ? ORDER BY adventurer", (row["id"],)
        )
        ideas.append(
            {
                "uid": creations.uid("idea", row["id"]),
                "id": row["id"],
                "uuid": row["uuid"],
                "title": row["title"],
                "description": row["description"],
                "requester": row["requester"],
                "deadline": row["deadline"],
                "project": row["project"],
                "created_at": row["created_at"],
                "parties": [link["party"] for link in links if link["party"] in party_names],
                "adventurers": [link["adventurer"] for link in adventurers],
            }
        )
    return ideas


def _adventurers(conn, creations, left_out):
    adventurers = []
    for row in conn.execute("SELECT * FROM adventurers WHERE state IN ('active', 'done') ORDER BY id"):
        pending = (row["pending"] or "").strip()
        if row["state"] == "done" and pending.lower() in ("", _NOTHING_PENDING):
            left_out.append(_left_out("adventurer", str(row["id"]), "done with nothing pending"))
            continue
        adventurers.append(
            {
                "uid": creations.uid("adventurer", row["id"]),
                "id": row["id"],
                "project": row["project"],
                "job": row["job"],
                "task": row["task"],
                "state": row["state"],
                "pending": row["pending"],
                "health_job": row["health_job"],
                "reason": row["reason"],
                "started_at": row["started_at"],
                "done_at": row["done_at"],
            }
        )
    return adventurers


def _dungeons(conn, creations):
    return [
        {
            "uid": creations.uid("dungeon", row["slug"]),
            "slug": row["slug"],
            "project": row["project"],
            "title": row["title"],
            "goal": row["goal"],
            "done_when": row["done_when"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "items": _dungeon_items(conn, row["slug"]),
        }
        for row in conn.execute("SELECT * FROM dungeons WHERE state = 'open' ORDER BY slug")
    ]


def _dungeon_items(conn, slug):
    query = (
        "SELECT items.kind, items.ref, items.note, items.added_by, states.state FROM dungeon_items AS items"
        " LEFT JOIN dungeon_item_state AS states"
        " ON items.kind = 'item' AND states.dungeon = items.dungeon AND states.ref = items.ref"
        " WHERE items.dungeon = ? ORDER BY items.kind, items.ref"
    )
    return [dict(row) for row in conn.execute(query, (slug,))]


def _loot(conn, creations, owners, left_out):
    loot = []
    for row in conn.execute("SELECT * FROM loot WHERE state != 'discarded' ORDER BY id"):
        if (row["owner_kind"], row["owner"]) not in owners:
            left_out.append(_left_out("loot", str(row["id"]), f"its {row['owner_kind']} does not move"))
            continue
        loot.append({"uid": creations.uid("loot", row["id"]), **dict(row)})
    return loot
