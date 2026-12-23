from guild import cards, config, db, dungeon_render, dungeon_tree, events, identity, loot, names, pii, refs
from guild.errors import GuildError

ITEM_STATES = ("todo", "doing", "waiting", "done")


def _resolve_project(ctx, project):
    if project is None:
        return config.require_project(ctx.cwd, ctx.projects_dir)
    config.load_project(ctx.projects_dir, project)
    return project


def _validate_text(ctx, name, value, project):
    if value.strip() == "":
        raise GuildError("dungeon {} must not be empty".format(name), 1)
    patterns = pii.project_patterns(ctx.projects_dir, project)
    pii.validate_field(value, "dungeon " + name, pii.DUNGEON_TEXT_MAX_LENGTH, patterns)


def _record(ctx, project, kind, payload):
    party, _ = identity.resolve_actor(ctx.conn, ctx.session_id)
    events.record(ctx.conn, ctx.now, ctx.origin, party, ctx.session_id, project, kind, "local", payload)


def _actor_label(ctx):
    party, unbound = identity.resolve_actor(ctx.conn, ctx.session_id)
    return identity.actor_label(party, unbound)


def _require_dungeon(ctx, slug):
    row = ctx.conn.execute("SELECT * FROM dungeons WHERE slug = ?", (slug,)).fetchone()
    if row is None:
        raise GuildError("unknown dungeon '{}'".format(slug), 1)
    return row


def _require_open_dungeon(ctx, slug):
    row = _require_dungeon(ctx, slug)
    if row["state"] == "cleared":
        raise GuildError("dungeon '{}' is cleared".format(slug), 1)
    return row


def _is_linked(ctx, slug, kind, ref):
    row = ctx.conn.execute(
        "SELECT 1 FROM dungeon_items WHERE dungeon = ? AND kind = ? AND ref = ?", (slug, kind, ref)
    ).fetchone()
    return row is not None


def add(ctx, slug, title, goal, done_when, project):
    names.validate_name(slug, "dungeon slug")
    project_name = _resolve_project(ctx, project)
    for name, value in (("title", title), ("goal", goal), ("done-when", done_when)):
        _validate_text(ctx, name, value, project_name)
    with db.writing(ctx.conn):
        if ctx.conn.execute("SELECT 1 FROM dungeons WHERE slug = ?", (slug,)).fetchone() is not None:
            raise GuildError("dungeon '{}' already exists".format(slug), 1)
        payload = {
            "slug": slug,
            "project": project_name,
            "title": title,
            "goal": goal,
            "done_when": done_when,
            "created_by": _actor_label(ctx),
        }
        _record(ctx, project_name, "dungeon.added", payload)
    return "dungeon '{}' added".format(slug)


def _require_existing_piece(ctx, project, kind, ref):
    conn = ctx.conn
    if kind == "quest" and conn.execute("SELECT 1 FROM quests WHERE slug = ?", (ref,)).fetchone() is None:
        raise GuildError("unknown quest '{}'".format(ref), 1)
    if (
        kind == "epic"
        and conn.execute("SELECT 1 FROM epics WHERE project = ? AND epic = ?", (project, ref)).fetchone() is None
    ):
        raise GuildError("unknown epic '{}'".format(ref), 1)
    if kind == "task" and dungeon_tree.task_source(conn, project, *ref.split("/", 1)) is None:
        raise GuildError("unknown task '{}'".format(ref), 1)
    if kind == "pr" and not _pr_tracked(conn, ref):
        raise GuildError("PR '{}' is not tracked: track it first".format(ref), 1)
    if kind == "card" and not cards.card_known(ctx, project, config.load_project(ctx.projects_dir, project), ref):
        raise GuildError("unknown card '{}'".format(ref), 1)


def _pr_tracked(conn, ref):
    repo, number = ref.rsplit("#", 1)
    return conn.execute("SELECT 1 FROM prs WHERE repo = ? AND number = ?", (repo, int(number))).fetchone() is not None


def _validate_note(ctx, kind, note, project):
    if kind == "item" and (note is None or note.strip() == ""):
        raise GuildError("an item needs --note", 1)
    if note is not None:
        _validate_text(ctx, "note", note, project)


def link_in_writing(ctx, row, kind, ref, note):
    slug = row["slug"]
    _require_open_dungeon(ctx, slug)
    _require_existing_piece(ctx, row["project"], kind, ref)
    if _is_linked(ctx, slug, kind, ref):
        raise GuildError("{} '{}' is already linked to dungeon '{}'".format(kind, ref, slug), 1)
    payload = {"dungeon": slug, "kind": kind, "ref": ref, "note": note, "added_by": _actor_label(ctx)}
    _record(ctx, row["project"], "dungeon.linked", payload)


def require_linkable(ctx, slug, project):
    row = _require_open_dungeon(ctx, slug)
    if row["project"] != project:
        raise GuildError("dungeon '{}' belongs to project '{}'".format(slug, row["project"]), 1)
    return row


def link(ctx, slug, dungeon_ref, note):
    kind, ref = refs.parse_dungeon_ref(dungeon_ref)
    row = _require_open_dungeon(ctx, slug)
    _validate_note(ctx, kind, note, row["project"])
    with db.writing(ctx.conn):
        link_in_writing(ctx, row, kind, ref, note)
    return "{} '{}' linked to dungeon '{}'".format(kind, ref, slug)


def unlink(ctx, slug, dungeon_ref):
    kind, ref = refs.parse_dungeon_ref(dungeon_ref)
    _require_open_dungeon(ctx, slug)
    with db.writing(ctx.conn):
        row = _require_open_dungeon(ctx, slug)
        if not _is_linked(ctx, slug, kind, ref):
            raise GuildError("{} '{}' is not linked to dungeon '{}'".format(kind, ref, slug), 1)
        _record(ctx, row["project"], "dungeon.unlinked", {"dungeon": slug, "kind": kind, "ref": ref})
    return "{} '{}' unlinked from dungeon '{}'".format(kind, ref, slug)


def set_item(ctx, slug, dungeon_ref, state):
    kind, ref = refs.parse_dungeon_ref(dungeon_ref)
    if kind != "item":
        raise GuildError("only items have a manual state", 1)
    if state not in ITEM_STATES:
        raise GuildError("invalid item state '{}': expected {}".format(state, ", ".join(ITEM_STATES)), 1)
    _require_open_dungeon(ctx, slug)
    with db.writing(ctx.conn):
        row = _require_open_dungeon(ctx, slug)
        if not _is_linked(ctx, slug, kind, ref):
            raise GuildError("item '{}' is not linked to dungeon '{}'".format(ref, slug), 1)
        _record(ctx, row["project"], "dungeon.item_set", {"dungeon": slug, "ref": ref, "state": state})
    return "item '{}' is {}".format(ref, state)


def _node_line(node):
    line = "{} {}: {}".format(node["kind"], node["ref"], node["state"])
    if node["owner"] is not None:
        line += ", " + node["owner"]
    elif dungeon_tree.has_no_owner(node):
        line += ", no owner"
    if node["progress"] is not None:
        line += ", {}/{}".format(node["progress"]["done"], node["progress"]["total"])
    fraction = loot.fraction(node["loot"])
    if fraction is not None:
        line += ", loot " + fraction
    if node["after"] is not None:
        line += ", after " + node["after"]
    if node["asks"]:
        line += ", ask " + " ".join("#{}".format(ask_id) for ask_id in node["asks"])
    detail = node["next_step"] or node["note"]
    if detail:
        line += " — " + detail
    return line


def show(ctx, slug, tree_view, open_only, color):
    _require_dungeon(ctx, slug)
    tree = dungeon_tree.build(ctx.conn, slug)
    if tree_view:
        return dungeon_render.render(tree, color, open_only)
    lines = dungeon_render.header_lines(tree)
    lines.extend(_node_line(node) for node in tree["nodes"] if dungeon_render.visible(node, open_only))
    return lines + dungeon_render.loot_lines(tree)


def list_dungeons(ctx, project):
    project_name = _resolve_project(ctx, project)
    rows = ctx.conn.execute(
        "SELECT slug FROM dungeons WHERE project = ? ORDER BY state, slug", (project_name,)
    ).fetchall()
    if not rows:
        return ["none"]
    lines = []
    for row in rows:
        tree = dungeon_tree.build(ctx.conn, row["slug"])
        no_owner = tree["counts"]["no_owner"]
        loot_fraction = loot.fraction(tree["loot"])
        lines.append(
            "{} ({}) {}/{} — {}{}{}".format(
                tree["slug"],
                tree["state"],
                tree["counts"]["done"],
                tree["counts"]["total"],
                tree["title"],
                " [{} no owner]".format(no_owner) if no_owner else "",
                " loot " + loot_fraction if loot_fraction is not None else "",
            )
        )
    return lines


def suggest(ctx, project):
    project_name = _resolve_project(ctx, project)
    lines = dungeon_tree.suggestion_lines(dungeon_tree.suggestions(ctx.conn, project_name))
    return lines or ["none"]


def _open_pieces(ctx, slug):
    tree = dungeon_tree.build(ctx.conn, slug)
    return [
        "{} {}: {}".format(node["kind"], node["ref"], node["state"])
        for node in tree["nodes"]
        if node["state"] != "done"
    ]


def clear(ctx, slug, force):
    _require_open_dungeon(ctx, slug)
    with db.writing(ctx.conn):
        row = _require_open_dungeon(ctx, slug)
        pieces = _open_pieces(ctx, slug)
        if pieces and not force:
            raise GuildError(
                "dungeon '{}' has open pieces (use --force to clear anyway):\n{}".format(
                    slug, "\n".join("  " + piece for piece in pieces)
                ),
                1,
            )
        _record(ctx, row["project"], "dungeon.cleared", {"slug": slug})
    if not pieces:
        return "dungeon '{}' cleared".format(slug)
    return "dungeon '{}' cleared with {} open pieces:\n{}".format(
        slug, len(pieces), "\n".join("  " + piece for piece in pieces)
    )
