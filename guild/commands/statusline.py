from guild import config, identity, notices, raid_members, session_status
from guild.commands import raid as raid_commands


def _raid_label(ctx, row):
    if raid_commands.is_paused(ctx.conn, row["raid"]):
        return "{} ⏸".format(row["raid"])
    return row["raid"]


def _identity_parts(ctx, party, generation):
    raids = sorted(raid_members.member_raids(ctx.conn, ctx.now, party), key=lambda row: row["raid"])
    parts = []
    if raids:
        parts.append("⚔ " + ", ".join(_raid_label(ctx, row) for row in raids))
    parts.append("g{}".format(generation))
    return parts


def _place(ctx, binding):
    if binding is None:
        return config.resolve_project(ctx.cwd, config.load_all_projects(ctx.projects_dir))
    if binding["project"] is None:
        return binding["party"]
    return "{}/{}".format(binding["project"], binding["party"])


def render(ctx, session_id):
    binding = identity.resolve_binding(ctx.conn, session_id)
    project = binding["project"] if binding is not None else None
    party = binding["party"] if binding is not None else None
    total_open_asks = ctx.conn.execute("SELECT COUNT(*) AS n FROM asks WHERE state = 'open'").fetchone()["n"]
    active = notices.active_notices(ctx.conn, ctx.now)
    raid_member_of = raid_members.member_raid_names(ctx.conn, ctx.now, party)
    targeting = notices.targeting(active, project, True, raid_member_of)
    parts = []
    place = _place(ctx, binding)
    if place is not None:
        parts.append(place)
    if party is not None:
        parts.extend(_identity_parts(ctx, party, binding["generation"]))
    if total_open_asks:
        parts.append("⚑{} asks".format(total_open_asks))
    if targeting:
        noun = "notice" if len(targeting) == 1 else "notices"
        parts.append("{} {}".format(len(targeting), noun))
    blocked = len(session_status.blocked_rows(ctx.conn, None))
    if blocked:
        parts.append("⏸{} blocked".format(blocked))
    return " · ".join(parts)
