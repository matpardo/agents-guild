import json

from guild import identity, loot, party_progress, task_holders

STATES = ("done", "doing", "blocked", "waiting", "todo", "unknown")

_QUEST_TASK_STATES = {"done": "done", "active": "doing", "blocked": "blocked", "queued": "todo", "discarded": "unknown"}
_CARD_STATES = {"done": "done", "new": "todo"}
_OWNED_KINDS = ("quest", "epic", "task", "pr")
ITEM_STATES = ("todo", "doing", "waiting", "done")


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
        "loot": [],
        "after": None,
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
    quest = conn.execute('SELECT title, party, state, "after" FROM quests WHERE slug = ?', (slug,)).fetchone()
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
    node = _node("quest", slug, quest["title"], state, quest["party"], _union_asks(children), None, progress, children)
    node["loot"] = loot.entries(conn, "quest", slug)
    node["after"] = quest["after"]
    return node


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


def _no_owner_count(nodes):
    return sum(has_no_owner(node) + _no_owner_count(node["children"]) for node in nodes)


def _counts(nodes):
    counts = {"total": len(nodes)}
    for state in STATES:
        counts[state] = sum(1 for node in nodes if node["state"] == state)
    counts["no_owner"] = _no_owner_count(nodes)
    return counts


def _rolled_loot(conn, slug, nodes):
    rolled = [dict(entry, source="dungeon") for entry in loot.entries(conn, "dungeon", slug)]
    for node in nodes:
        if node["kind"] == "quest":
            rolled.extend(dict(entry, source="quest:" + node["ref"]) for entry in node["loot"])
    return rolled


def dependency_order(nodes):
    pending = list(nodes)
    ordered = []
    while pending:
        waiting = {node["ref"] for node in pending if node["kind"] == "quest"}
        ready = [node for node in pending if node["after"] not in waiting] or pending[:1]
        ordered.extend(ready)
        pending = [node for node in pending if not any(node is done for done in ready)]
    return ordered


def _open_owned(nodes):
    return [node for node in nodes if node["state"] not in ("done", "unknown") and node["owner"] is not None]


def _order_conflict(pieces):
    quests = {node["ref"]: node for node in pieces if node["kind"] == "quest"}
    for node in pieces:
        before = quests.get(node["after"])
        if before is not None and before["owner"] != node["owner"]:
            return "quest {} ({}) runs after quest {} ({})".format(
                node["ref"], node["owner"], before["ref"], before["owner"]
            )
    return None


def _open_prs(pieces):
    prs = [node for node in pieces if node["kind"] == "pr"]
    prs.extend(child for node in pieces for child in node["children"] if child["kind"] == "pr")
    return _open_owned(prs)


def _file_conflict(conn, pieces):
    touched = {}
    for pr in _open_prs(pieces):
        repo, number = pr["ref"].rsplit("#", 1)
        rows = conn.execute(
            "SELECT path FROM pr_files WHERE repo = ? AND number = ? ORDER BY path", (repo, int(number))
        )
        for row in rows.fetchall():
            touched.setdefault((repo, row["path"]), []).append(pr)
    for (_, path), prs in sorted(touched.items()):
        if len({pr["owner"] for pr in prs}) > 1:
            return "{} and {} both touch {}".format(prs[0]["ref"], prs[-1]["ref"], path)
    return None


def verdict(conn, nodes):
    pieces = _open_owned(nodes)
    if len({node["owner"] for node in pieces}) < 2:
        return {"mode": "parallel", "reason": "at most one owner holds the open pieces"}
    reason = _order_conflict(pieces) or _file_conflict(conn, pieces)
    if reason is not None:
        return {"mode": "raid", "reason": reason}
    return {"mode": "parallel", "reason": "the open pieces of different owners share no files and no order"}


def build(conn, slug):
    row = conn.execute("SELECT * FROM dungeons WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        return None
    items = conn.execute(
        "SELECT * FROM dungeon_items WHERE dungeon = ? ORDER BY added_at, kind, ref", (slug,)
    ).fetchall()
    asks = _ask_map(conn)
    nodes = dependency_order([_top_node(conn, row["project"], item, asks) for item in items])
    rolled = _rolled_loot(conn, slug, nodes)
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
        "loot": rolled,
        "loot_counts": loot.counts(rolled),
        "verdict": verdict(conn, nodes),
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


def open_for_project(conn, project):
    return conn.execute(
        "SELECT slug, title FROM dungeons WHERE project = ? AND state = 'open' ORDER BY slug", (project,)
    ).fetchall()


def quest_pairs(slug, epic):
    pairs = [("quest", slug)]
    if epic is not None:
        pairs.append(("epic", epic))
    return pairs


def task_pairs(quest, tid, epic):
    return [("task", "{}/{}".format(quest, tid))] + quest_pairs(quest, epic)


def covering(conn, project, pairs):
    clause = " OR ".join("(i.kind = ? AND i.ref = ?)" for _ in pairs)
    params = [project] + [value for pair in pairs for value in pair]
    return conn.execute(
        "SELECT d.slug AS dungeon, i.kind AS kind, i.ref AS ref FROM dungeon_items i"
        " JOIN dungeons d ON d.slug = i.dungeon"
        " WHERE d.state = 'open' AND d.project = ? AND ({}) ORDER BY d.slug, i.kind".format(clause),
        params,
    ).fetchall()


def hint_lines(conn, project, link_ref, pairs):
    covered = covering(conn, project, pairs)
    if covered:
        return [
            "covered by dungeon {} through {} {}".format(row["dungeon"], row["kind"], row["ref"]) for row in covered
        ]
    dungeons = open_for_project(conn, project)
    if not dungeons:
        return []
    listing = ", ".join("{} ({})".format(row["slug"], row["title"]) for row in dungeons)
    return ["open dungeons: {}; link with: guild dungeon link <dungeon> {}".format(listing, link_ref)]


def _linked(conn, project):
    rows = conn.execute(
        "SELECT i.kind AS kind, i.ref AS ref FROM dungeon_items i JOIN dungeons d ON d.slug = i.dungeon"
        " WHERE d.state = 'open' AND d.project = ?",
        (project,),
    ).fetchall()
    return {(row["kind"], row["ref"]) for row in rows}


def _epic_suggestions(conn, project, linked):
    rows = conn.execute(
        "SELECT epic, party FROM quests WHERE project = ? AND state = 'active' AND epic IS NOT NULL"
        " AND party IS NOT NULL ORDER BY epic, party",
        (project,),
    ).fetchall()
    parties = {}
    for row in rows:
        parties.setdefault(row["epic"], set()).add(row["party"])
    return [
        {"kind": "epic", "ref": epic, "parties": sorted(names)}
        for epic, names in sorted(parties.items())
        if len(names) >= 2 and ("epic", epic) not in linked
    ]


def _card_suggestions(conn, project, linked):
    rows = conn.execute(
        "SELECT key, parent_key FROM cards WHERE project = ? AND parent_key IS NOT NULL"
        " AND status_category != 'done' ORDER BY parent_key, key",
        (project,),
    ).fetchall()
    children = {}
    for row in rows:
        if ("card", row["key"]) not in linked:
            children.setdefault(row["parent_key"], []).append(row["key"])
    return [
        {"kind": "cards", "ref": parent, "cards": keys}
        for parent, keys in sorted(children.items())
        if len(keys) >= 2 and ("card", parent) not in linked
    ]


def _loose_suggestions(conn, project, linked):
    rows = conn.execute(
        "SELECT q.slug AS slug, (SELECT COUNT(*) FROM quest_tasks qt WHERE qt.quest = q.slug"
        " AND qt.state != 'discarded') AS tasks FROM quests q"
        " WHERE q.project = ? AND q.state = 'active' AND q.epic IS NULL ORDER BY q.slug",
        (project,),
    ).fetchall()
    quests = [{"slug": row["slug"], "tasks": row["tasks"]} for row in rows if ("quest", row["slug"]) not in linked]
    if not quests:
        return []
    return [{"kind": "loose", "quests": quests}]


def suggestions(conn, project):
    linked = _linked(conn, project)
    return (
        _epic_suggestions(conn, project, linked)
        + _card_suggestions(conn, project, linked)
        + _loose_suggestions(conn, project, linked)
    )


def _plural(count, word):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def _suggestion_line(suggestion):
    if suggestion["kind"] == "epic":
        return "possible dungeon: epic {} spans parties {}".format(suggestion["ref"], ", ".join(suggestion["parties"]))
    if suggestion["kind"] == "cards":
        return "possible dungeon: cards under {}: {}".format(suggestion["ref"], ", ".join(suggestion["cards"]))
    quests = ", ".join(
        "quest {} ({})".format(quest["slug"], _plural(quest["tasks"], "task")) for quest in suggestion["quests"]
    )
    return "ungrouped loose work: {}".format(quests)


def suggestion_lines(suggestions_list):
    return [_suggestion_line(suggestion) for suggestion in suggestions_list]


def suggestion_models(conn, project_names):
    models_list = [
        {"project": name, "lines": suggestion_lines(suggestions(conn, name))} for name in sorted(project_names)
    ]
    return [model for model in models_list if model["lines"]]


_CACHED_MODELS = {}


def _ledger_mark(conn):
    database = conn.execute("PRAGMA database_list").fetchone()["file"]
    row = conn.execute("SELECT MAX(seq) AS last, COUNT(*) AS total FROM events").fetchone()
    return database, row["last"], row["total"]


def cached_models(conn, project_names):
    key = (_ledger_mark(conn), tuple(sorted(project_names)))
    hit = _CACHED_MODELS.get(key)
    if hit is not None:
        return hit
    fresh = {"dungeons": models(conn, project_names), "suggestions": suggestion_models(conn, project_names)}
    _CACHED_MODELS.clear()
    _CACHED_MODELS[key] = fresh
    return fresh
