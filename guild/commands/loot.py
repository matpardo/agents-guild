from guild import config, db, events, identity, loot, pii
from guild.errors import GuildError
from guild.ids import next_id


def _record(ctx, project, kind, payload):
    party, _ = identity.resolve_actor(ctx.conn, ctx.session_id)
    events.record(ctx.conn, ctx.now, ctx.origin, party, ctx.session_id, project, kind, "local", payload)


def _actor_label(ctx):
    party, unbound = identity.resolve_actor(ctx.conn, ctx.session_id)
    return identity.actor_label(party, unbound)


def validate_specs(ctx, project, specs):
    pairs = [loot.parse_spec(spec) for spec in specs]
    for kind, text in pairs:
        loot.validate(ctx.projects_dir, project, kind, text)
    return pairs


def record_added(ctx, project, owner_kind, owner, kind, text):
    payload = {
        "id": next_id(ctx.conn, "loot"),
        "owner_kind": owner_kind,
        "owner": owner,
        "project": project,
        "kind": kind,
        "text": text,
        "added_by": _actor_label(ctx),
    }
    _record(ctx, project, "loot.added", payload)
    return payload["id"]


def _owner_project(ctx, owner_kind, owner):
    if owner_kind == "quest":
        row = ctx.conn.execute("SELECT project, state FROM quests WHERE slug = ?", (owner,)).fetchone()
        if row is None:
            raise GuildError("unknown quest '{}'".format(owner), 1)
        if row["state"] != "active":
            raise GuildError("quest '{}' is already {}".format(owner, row["state"]), 1)
        return row["project"]
    row = ctx.conn.execute("SELECT project, state FROM dungeons WHERE slug = ?", (owner,)).fetchone()
    if row is None:
        raise GuildError("unknown dungeon '{}'".format(owner), 1)
    if row["state"] == "cleared":
        raise GuildError("dungeon '{}' is cleared".format(owner), 1)
    return row["project"]


def add(ctx, owner_ref, kind, text):
    owner_kind, owner = loot.parse_owner(owner_ref)
    text = text.strip()
    with db.writing(ctx.conn):
        project = _owner_project(ctx, owner_kind, owner)
        loot.validate(ctx.projects_dir, project, kind, text)
        loot_id = record_added(ctx, project, owner_kind, owner, kind, text)
    return "loot #{} added to {} '{}'".format(loot_id, owner_kind, owner)


def _require_loot(ctx, loot_id):
    row = ctx.conn.execute("SELECT * FROM loot WHERE id = ?", (loot_id,)).fetchone()
    if row is None or row["state"] == "discarded":
        raise GuildError("unknown loot #{}".format(loot_id), 1)
    return row


def set_state(ctx, loot_id, state):
    if state not in loot.DUNGEON_STATES:
        raise GuildError("invalid loot state '{}': expected {}".format(state, ", ".join(loot.DUNGEON_STATES)), 1)
    with db.writing(ctx.conn):
        row = _require_loot(ctx, loot_id)
        if row["owner_kind"] == "quest":
            raise GuildError("loot #{} follows its quest: it drops when the quest is done".format(loot_id), 1)
        _record(ctx, row["project"], "loot.set", {"id": loot_id, "state": state})
    return "loot #{} is {}".format(loot_id, state)


def discard(ctx, loot_id, reason):
    with db.writing(ctx.conn):
        row = _require_loot(ctx, loot_id)
        pii.validate_reason(reason, ctx.projects_dir, row["project"])
        _record(ctx, row["project"], "loot.discarded", {"id": loot_id, "reason": reason})
    return "loot #{} discarded".format(loot_id)


def list_loot(ctx, owner_ref, project):
    owner_kind, owner = (None, None) if owner_ref is None else loot.parse_owner(owner_ref)
    if project is not None:
        config.load_project(ctx.projects_dir, project)
    rows = loot.list_rows(ctx.conn, owner_kind, owner, project)
    if not rows:
        return ["none"]
    return [
        "#{} {}:{} {} {} — {}".format(
            row["id"], row["owner_kind"], row["owner"], row["kind"], row["state"], row["text"]
        )
        for row in rows
    ]
