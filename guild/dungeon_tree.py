import json

from guild import identity, party_progress, task_holders

STATES = ("done", "doing", "blocked", "waiting", "todo", "unknown")

_QUEST_TASK_STATES = {"done": "done", "active": "doing", "blocked": "blocked", "queued": "todo", "discarded": "unknown"}
_CARD_STATES = {"done": "done", "new": "todo"}
_OWNED_KINDS = ("quest", "epic", "task", "pr")


def _node(kind, ref, title, state, owner, asks, next_step, progress, children):
    return {
        "kind": kind,
        "ref": ref,
        "title": title,
        "note": None,
        "state": state,
        "owner": owner,
        "asks": sorted(asks),
        "next_step": next_step,
        "progress": progress,
        "added_by": None,
        "added_at": None,
        "children": children,
    }


def _unknown(kind, ref):
    return _node(kind, ref, ref, "unknown", None, [], None, None, [])


def _rollup(states):
    if not states:
        return "unknown"
    if all(state == "done" for state in states):
        return "done"
    if "doing" in states:
        return "doing"
    if "blocked" in states:
        return "blocked"
    if "done" in states:
        return "doing"
    return "todo"


def _ask_map(conn):
    mapping = {}
    for row in conn.execute("SELECT id, refs FROM asks WHERE state = 'open' ORDER BY id").fetchall():
        for ref in json.loads(row["refs"]):
            mapping.setdefault(ref, set()).add(row["id"])
    return mapping


def _next_step(blocked_reason, ask_ids, waits):
    if blocked_reason:
        return blocked_reason
    if ask_ids:
        return "ask {} open".format(" ".join("#{}".format(ask_id) for ask_id in sorted(ask_ids)))
    return waits or None


def _union_asks(children):
    return {ask_id for child in children for ask_id in child["asks"]}


def task_source(conn, project, head, tid):
    if conn.execute("SELECT 1 FROM quest_tasks WHERE quest = ? AND tid = ?", (head, tid)).fetchone() is not None:
        return "quest"
    if conn.execute("SELECT 1 FROM tasks WHERE project = ? AND epic = ? AND tid = ?", (project, head, tid)).fetchone():
        return "epic"
    return None


def _adventurer_owner(conn, project, epic, tid):
    adventurer = task_holders.adventurer_holder(conn, project, epic, tid)
    if adventurer is None:
        return None
    return identity.adventurer_label(adventurer)


def _quest_task_node(conn, quest, tid, display_ref, display_title, asks):
    row = conn.execute(
        "SELECT qt.title AS title, qt.state AS state, qt.blocked_reason AS blocked_reason,"
        " q.party AS party, q.project AS project, q.epic AS epic"
        " FROM quest_tasks qt JOIN quests q ON q.slug = qt.quest WHERE qt.quest = ? AND qt.tid = ?",
        (quest, tid),
    ).fetchone()
    if row is None:
        return _unknown("task", display_ref)
    owner = row["party"] or _adventurer_owner(conn, row["project"], row["epic"] or quest, tid)
    ask_ids = asks.get("task:{}/{}".format(quest, tid), set())
    return _node(
        "task",
        display_ref,
        display_title or row["title"],
        _QUEST_TASK_STATES[row["state"]],
        owner,
        ask_ids,
        _next_step(row["blocked_reason"], ask_ids, None),
        None,
        [],
    )


def _epic_task_node(conn, project, epic, tid, asks):
    ref = "{}/{}".format(epic, tid)
    sdd = conn.execute(
        "SELECT title, sdd_status FROM tasks WHERE project = ? AND epic = ? AND tid = ?", (project, epic, tid)
    ).fetchone()
    if sdd is None:
        return _unknown("task", ref)
    cover = conn.execute(
        "SELECT qt.quest AS quest FROM quest_tasks qt JOIN quests q ON q.slug = qt.quest"
        " WHERE q.project = ? AND q.epic = ? AND qt.tid = ? AND qt.state != 'discarded' ORDER BY q.slug LIMIT 1",
        (project, epic, tid),
    ).fetchone()
    if cover is not None:
        return _quest_task_node(conn, cover["quest"], tid, ref, sdd["title"], asks)
    ask_ids = asks.get("task:{}".format(ref), set())
    state = "done" if sdd["sdd_status"] == "done" else "todo"
    owner = _adventurer_owner(conn, project, epic, tid)
    return _node("task", ref, sdd["title"], state, owner, ask_ids, _next_step(None, ask_ids, None), None, [])


def _task_node(conn, project, head, tid, asks):
    source = task_source(conn, project, head, tid)
    ref = "{}/{}".format(head, tid)
    if source == "quest":
        return _quest_task_node(conn, head, tid, ref, None, asks)
    if source == "epic":
        return _epic_task_node(conn, project, head, tid, asks)
    return _unknown("task", ref)


def _pr_state(row):
    if row["gh_state"] == "MERGED" or row["lifecycle"] == "merged":
        return "done"
    if row["lifecycle"] == "closed":
        return "unknown"
    if row["blocked_external"]:
        return "blocked"
    if row["lifecycle"] == "ready":
        return "waiting"
    return "doing"


def _pr_owner(row):
    if row["party"]:
        return row["party"]
    if row["adventurer"] is not None:
        return identity.adventurer_label(row["adventurer"])
    return None


def _pr_node_from_row(row, asks):
    ref = "{}#{}".format(row["repo"], row["number"])
    state = _pr_state(row)
    ask_ids = asks.get("pr:" + ref, set())
    if state == "done":
        next_step = None
    elif row["lifecycle"] == "closed":
        next_step = "closed without merge"
    else:
        next_step = _next_step(row["blocked_external"], ask_ids, row["waits"])
    return _node("pr", ref, row["title"] or ref, state, _pr_owner(row), ask_ids, next_step, None, [])


def _pr_node(conn, ref, asks):
    repo, number = ref.rsplit("#", 1)
    row = conn.execute("SELECT * FROM prs WHERE repo = ? AND number = ?", (repo, int(number))).fetchone()
    if row is None:
        return _unknown("pr", ref)
    return _pr_node_from_row(row, asks)


def _quest_node(conn, project, slug, asks):
    quest = conn.execute("SELECT title, party, state FROM quests WHERE slug = ?", (slug,)).fetchone()
    if quest is None:
        return _unknown("quest", slug)
    tids = conn.execute(
        "SELECT tid FROM quest_tasks WHERE quest = ? AND state != 'discarded' ORDER BY tid", (slug,)
    ).fetchall()
    tasks = [_task_node(conn, project, slug, row["tid"], asks) for row in tids]
    prs = conn.execute("SELECT * FROM prs WHERE task_quest = ? ORDER BY repo, number", (slug,)).fetchall()
    children = tasks + [_pr_node_from_row(row, asks) for row in prs]
    state = "done" if quest["state"] == "done" else _rollup([task["state"] for task in tasks])
    counts = party_progress.task_counts(conn, slug)
    progress = {"done": counts["done"], "total": counts["total"]}
    return _node("quest", slug, quest["title"], state, quest["party"], _union_asks(children), None, progress, children)


def _epic_owner(children):
    owners = sorted({child["owner"] for child in children if child["owner"] is not None})
    return ", ".join(owners) or None


def _epic_node(conn, project, epic, asks):
    row = conn.execute("SELECT title FROM epics WHERE project = ? AND epic = ?", (project, epic)).fetchone()
    if row is None:
        return _unknown("epic", epic)
    tids = conn.execute(
        "SELECT tid FROM tasks WHERE project = ? AND epic = ? ORDER BY order_idx IS NULL, order_idx, tid",
        (project, epic),
    ).fetchall()
    children = [_epic_task_node(conn, project, epic, tid["tid"], asks) for tid in tids]
    states = [child["state"] for child in children]
    progress = {"done": states.count("done"), "total": len(states)}
    return _node(
        "epic",
        epic,
        row["title"] or epic,
        _rollup(states),
        _epic_owner(children),
        _union_asks(children),
        None,
        progress,
        children,
    )


def _card_node(conn, project, key, asks):
    row = conn.execute("SELECT status_category FROM cards WHERE project = ? AND key = ?", (project, key)).fetchone()
    if row is None:
        return _unknown("card", key)
    ask_ids = asks.get("card:" + key, set())
    state = _CARD_STATES.get(row["status_category"], "doing")
    return _node("card", key, key, state, None, ask_ids, _next_step(None, ask_ids, None), None, [])


def _item_node(conn, dungeon, ref, note):
    row = conn.execute("SELECT state FROM dungeon_item_state WHERE dungeon = ? AND ref = ?", (dungeon, ref)).fetchone()
    state = "todo" if row is None else row["state"]
    return _node("item", ref, note, state, None, [], None, None, [])


def _top_node(conn, project, item, asks):
    kind, ref = item["kind"], item["ref"]
    if kind == "quest":
        node = _quest_node(conn, project, ref, asks)
    elif kind == "epic":
        node = _epic_node(conn, project, ref, asks)
    elif kind == "task":
        head, tid = ref.split("/", 1)
        node = _task_node(conn, project, head, tid, asks)
    elif kind == "pr":
        node = _pr_node(conn, ref, asks)
    elif kind == "card":
        node = _card_node(conn, project, ref, asks)
    else:
        node = _item_node(conn, item["dungeon"], ref, item["note"])
    node["note"] = item["note"]
    node["added_by"] = item["added_by"]
    node["added_at"] = item["added_at"]
    return node


def has_no_owner(node):
    return node["state"] != "done" and node["kind"] in _OWNED_KINDS and node["owner"] is None


def _counts(nodes):
    counts = {"total": len(nodes)}
    for state in STATES:
        counts[state] = sum(1 for node in nodes if node["state"] == state)
    counts["no_owner"] = sum(1 for node in nodes if has_no_owner(node))
    return counts


def build(conn, slug):
    row = conn.execute("SELECT * FROM dungeons WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        return None
    items = conn.execute(
        "SELECT * FROM dungeon_items WHERE dungeon = ? ORDER BY added_at, kind, ref", (slug,)
    ).fetchall()
    asks = _ask_map(conn)
    nodes = [_top_node(conn, row["project"], item, asks) for item in items]
    return {
        "slug": row["slug"],
        "project": row["project"],
        "title": row["title"],
        "goal": row["goal"],
        "done_when": row["done_when"],
        "state": row["state"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "counts": _counts(nodes),
        "nodes": nodes,
    }


def models(conn, project_names):
    marks = ",".join("?" for _ in project_names)
    rows = conn.execute(
        "SELECT slug FROM dungeons WHERE project IN ({}) ORDER BY state = 'cleared', slug".format(marks),
        sorted(project_names),
    ).fetchall()
    return [build(conn, row["slug"]) for row in rows]


def slugs_for_party(conn, party):
    rows = conn.execute(
        "SELECT DISTINCT d.slug AS slug FROM dungeons d"
        " JOIN dungeon_items i ON i.dungeon = d.slug AND i.kind = 'quest'"
        " JOIN quests q ON q.slug = i.ref"
        " WHERE d.state = 'open' AND q.party = ? AND q.state = 'active' ORDER BY d.slug",
        (party,),
    ).fetchall()
    return [row["slug"] for row in rows]


def dungeons_by_quest(conn):
    rows = conn.execute(
        "SELECT i.ref AS quest, d.slug AS slug FROM dungeon_items i JOIN dungeons d ON d.slug = i.dungeon"
        " WHERE i.kind = 'quest' AND d.state = 'open' ORDER BY d.slug"
    ).fetchall()
    mapping = {}
    for row in rows:
        mapping.setdefault(row["quest"], []).append(row["slug"])
    return mapping


def quest_tag(dungeons, quest):
    if quest not in dungeons:
        return ""
    return " [dungeon {}]".format(", ".join(dungeons[quest]))
