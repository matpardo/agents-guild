import functools
import hashlib
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs

from guild import context, db, origin, paths, timeutil, tmux_windows
from guild.commands import adventurer as adventurer_commands
from guild.commands import ask as ask_commands
from guild.commands import base_pause as base_pause_commands
from guild.commands import board as board_commands
from guild.commands import compact as compact_commands
from guild.commands import dungeon as dungeon_commands
from guild.commands import handoff as handoff_commands
from guild.commands import history as history_commands
from guild.commands import idea as idea_commands
from guild.commands import loot as loot_commands
from guild.commands import memory as memory_commands
from guild.commands import migrate as migrate_commands
from guild.commands import migrate_import as migrate_import_commands
from guild.commands import notice as notice_commands
from guild.commands import officer as officer_commands
from guild.commands import party as party_commands
from guild.commands import party_goto as party_goto_commands
from guild.commands import pr as pr_commands
from guild.commands import quest as quest_commands
from guild.commands import raid_pause as raid_pause_commands
from guild.commands import realm as realm_commands
from guild.commands import resources as resources_commands
from guild.commands import revive as revive_commands
from guild.commands import task as task_commands
from guild.errors import GuildError
from guild.resources import report as resources_report

_RESOURCES_SINCE = "1d"
_STALE_PLAN = "the plan changed since the preview: nothing was written; preview again"


def board_context():
    conn = db.connect(paths.db_path())
    return context.RunContext(
        conn,
        None,
        None,
        timeutil.utcnow(),
        None,
        paths.claude_sessions_dir(),
        paths.projects_config_dir(),
        paths.state_dir(),
    )


def _action_context():
    conn = db.connect(paths.db_path())
    return context.RunContext(
        conn,
        None,
        Path.cwd(),
        timeutil.utcnow(),
        origin.current_origin(),
        paths.claude_sessions_dir(),
        paths.projects_config_dir(),
        paths.state_dir(),
    )


def history_model(query):
    params = parse_qs(query)

    def build(ctx):
        return history_commands.build_model(
            ctx.conn,
            ctx.now,
            _first_param(params, "party"),
            _first_param(params, "raid"),
            _first_param(params, "project"),
            ctx.projects_dir,
        )

    return build


def resources_model(query):
    params = parse_qs(query)
    since = _first_param(params, "since") or _RESOURCES_SINCE

    def build(ctx):
        return resources_report.build_model(ctx.conn, ctx.now, _first_param(params, "project"), since, ctx.projects_dir)

    return build


def answered_asks_model(query):
    page_text = _first_param(parse_qs(query), "page")

    def build(ctx):
        if page_text is None:
            return board_commands.answered_asks_model(ctx.conn, 1)
        if not page_text.isdigit():
            raise GuildError("page must be a positive integer", 1)
        return board_commands.answered_asks_model(ctx.conn, int(page_text))

    return build


def _first_param(params, name):
    values = params.get(name)
    if not values:
        return None
    return values[0]


def run_ask_action(action, ask_id, payload):
    ctx = _action_context()
    try:
        if action == "answer":
            return ask_commands.answer(ctx, ask_id, payload["answer"])
        return ask_commands.dismiss(ctx, ask_id)
    finally:
        ctx.conn.close()


def run_notice_action(action, notice_id):
    ctx = _action_context()
    try:
        if action == "seen":
            return notice_commands.mark_seen(ctx, notice_id)
        return notice_commands.mark_unseen(ctx, notice_id)
    finally:
        ctx.conn.close()


def run_seen_all():
    ctx = _action_context()
    try:
        return notice_commands.mark_all_seen(ctx)
    finally:
        ctx.conn.close()


def run_notice_create(payload):
    ctx = _action_context()
    try:
        return notice_commands.create(ctx, payload["text"], payload["to"], payload["ttl"], None)
    finally:
        ctx.conn.close()


IDEA_TEXT_KEYS = ("title", "description", "requester", "deadline", "project")


def run_idea_create(payload):
    ctx = _action_context()
    try:
        return idea_commands.add(
            ctx,
            payload["title"],
            payload["description"],
            payload.get("requester"),
            payload.get("deadline"),
            payload.get("project"),
        )
    finally:
        ctx.conn.close()


def _idea_export_file(prefix):
    directory = paths.ensure_private_dir(paths.idea_exports_dir())
    return str(directory / "{}-{}.md".format(prefix, secrets.token_hex(4)))


def run_idea_export(payload):
    ctx = _action_context()
    try:
        return idea_commands.export_ids(ctx, payload["ids"], payload["destination"], _idea_export_file("ideas"))
    finally:
        ctx.conn.close()


def run_idea_export_project(payload):
    ctx = _action_context()
    try:
        return idea_commands.export_project(ctx, payload["project"], payload["destination"], _idea_export_file("ideas"))
    finally:
        ctx.conn.close()


def run_idea_import(payload):
    ctx = _action_context()
    try:
        return idea_commands.import_text(ctx, payload["text"], _idea_export_file("receipt"), payload.get("project"))
    finally:
        ctx.conn.close()


def run_idea_confirm_export(payload):
    ctx = _action_context()
    try:
        return idea_commands.confirm_export_text(ctx, payload["text"])
    finally:
        ctx.conn.close()


def run_idea_action(action, idea_id, payload):
    ctx = _action_context()
    try:
        if action == "delete":
            return idea_commands.delete(ctx, idea_id)
        if action == "unexport":
            return idea_commands.unexport(ctx, idea_id)
        if action == "link" and "adventurer" in payload:
            return idea_commands.link_for_adventurer(ctx, idea_id, payload["adventurer"])
        if action == "unlink" and "adventurer" in payload:
            return idea_commands.unlink_for_adventurer(ctx, idea_id, payload["adventurer"])
        if action == "link":
            return idea_commands.link_for_party(ctx, idea_id, payload["party"])
        if action == "unlink":
            return idea_commands.unlink_for_party(ctx, idea_id, payload["party"])
        fields = {key: payload[key] for key in IDEA_TEXT_KEYS if key in payload}
        return idea_commands.edit(ctx, idea_id, fields)
    finally:
        ctx.conn.close()


def run_quest_create(payload):
    ctx = _action_context()
    try:
        return quest_commands.add_open(
            ctx,
            payload["project"],
            payload["slug"],
            payload["title"],
            payload["epic"],
            payload["tasks"],
            payload["dungeon"],
        )
    finally:
        ctx.conn.close()


def run_quest_action(action, slug, payload):
    ctx = _action_context()
    try:
        if action == "take":
            return quest_commands.take_for_party(ctx, slug, payload["party"])
        return quest_commands.release_for_owner(ctx, slug)
    finally:
        ctx.conn.close()


def run_quest_order(slug, payload):
    ctx = _action_context()
    try:
        return quest_commands.order_for_owner(ctx, slug, payload["after"])
    finally:
        ctx.conn.close()


def run_dungeon_add(payload):
    ctx = _action_context()
    try:
        return dungeon_commands.add(
            ctx, payload["slug"], payload["title"], payload["goal"], payload["done_when"], payload["project"]
        )
    finally:
        ctx.conn.close()


def run_dungeon_action(action, slug, payload):
    ctx = _action_context()
    try:
        if action == "link":
            return dungeon_commands.link(ctx, slug, payload["ref"], payload["note"])
        if action == "unlink":
            return dungeon_commands.unlink(ctx, slug, payload["ref"])
        if action == "set-item":
            return dungeon_commands.set_item(ctx, slug, payload["ref"], payload["state"])
        return dungeon_commands.clear(ctx, slug, payload["force"])
    finally:
        ctx.conn.close()


def run_loot_add(payload):
    ctx = _action_context()
    try:
        return loot_commands.add(ctx, payload["owner"], payload["kind"], payload["text"])
    finally:
        ctx.conn.close()


def run_loot_action(action, loot_id, payload):
    ctx = _action_context()
    try:
        if action == "set":
            return loot_commands.set_state(ctx, loot_id, payload["state"])
        return loot_commands.discard(ctx, loot_id, payload["reason"])
    finally:
        ctx.conn.close()


def run_adventurer_dismiss(adventurer_id):
    ctx = _action_context()
    try:
        return adventurer_commands.dismiss(ctx, adventurer_id)
    finally:
        ctx.conn.close()


def run_adventurers_dismiss_done(payload):
    ctx = _action_context()
    try:
        return adventurer_commands.dismiss_done(ctx, payload["ids"])
    finally:
        ctx.conn.close()


def run_revive(party_names, adventurer_ids, select_all, starred_only):
    ctx = _action_context()
    try:
        return revive_commands.run(
            ctx,
            party_names,
            adventurer_ids,
            select_all,
            starred_only,
            False,
            paths.claude_projects_dir(),
            tmux_windows.Tmux(),
            None,
        )
    finally:
        ctx.conn.close()


def run_party_goto(party, window):
    ctx = _action_context()
    try:
        return party_goto_commands.goto_from_board(ctx, party, window, tmux_windows.Tmux())
    finally:
        ctx.conn.close()


def run_base_action(action, repo):
    ctx = _action_context()
    try:
        if action == "pause":
            return base_pause_commands.pause(ctx, repo)
        return base_pause_commands.resume(ctx, repo)
    finally:
        ctx.conn.close()


def run_raid_action(action, raid_name):
    ctx = _action_context()
    try:
        if action == "pause":
            return raid_pause_commands.pause(ctx, raid_name)
        return raid_pause_commands.resume(ctx, raid_name)
    finally:
        ctx.conn.close()


def run_memory_action(party, seq):
    ctx = _action_context()
    try:
        return memory_commands.rm(ctx, "{}/{}".format(party, seq))
    finally:
        ctx.conn.close()


def run_party_handoff_action(party):
    ctx = _action_context()
    try:
        return handoff_commands.run_for_party(ctx, party)
    finally:
        ctx.conn.close()


def run_party_goal_action(party, payload):
    ctx = _action_context()
    try:
        return party_commands.set_goal(ctx, party, payload.get("goal"), payload.get("done_when"))
    finally:
        ctx.conn.close()


def run_party_star_action(action, party):
    ctx = _action_context()
    try:
        if action == "star":
            return party_commands.star(ctx, party)
        return party_commands.unstar(ctx, party)
    finally:
        ctx.conn.close()


def run_party_park_action(action, party, payload):
    ctx = _action_context()
    try:
        if action == "park":
            return party_commands.park(ctx, party, payload["reason"])
        return party_commands.unpark(ctx, party)
    finally:
        ctx.conn.close()


def run_officer_action(action, payload):
    ctx = _action_context()
    try:
        if action == "keep":
            return officer_commands.keep(ctx, payload["party"], payload["reason"], payload["until"])
        if action == "unkeep":
            return officer_commands.unkeep(ctx, payload["party"])
        if action == "resolve":
            return officer_commands.resolve(ctx, payload["ref"], payload["reason"])
        return officer_commands.reopen(ctx, payload["ref"])
    finally:
        ctx.conn.close()


def run_compact():
    ctx = _action_context()
    try:
        return compact_commands.run(ctx, False)
    finally:
        ctx.conn.close()


def run_resources_collect():
    ctx = _action_context()
    try:
        return resources_commands.run_collect(ctx)
    finally:
        ctx.conn.close()


def run_realm_refresh():
    ctx = _action_context()
    try:
        return realm_commands.realm_status_model(ctx)
    finally:
        ctx.conn.close()


def run_realm_doctor():
    ctx = _action_context()
    try:
        lines = realm_commands.doctor_lines(ctx)
    finally:
        ctx.conn.close()
    return {
        "ok": all(passed for passed, _ in lines),
        "lines": [{"passed": passed, "text": text} for passed, text in lines],
    }


def run_realm_inbox_refresh():
    ctx = _action_context()
    try:
        return realm_commands.inbox_model(ctx, None)
    finally:
        ctx.conn.close()


def run_realm_inbox_action(action, file_id):
    if action == "fetch":
        return realm_commands.fetch(file_id, str(paths.realm_files_dir()), None)
    return {"message": realm_commands.drop(file_id, None)}


def run_task_move_action(quest, tid, payload):
    ctx = _action_context()
    try:
        return task_commands.move_for_owner(ctx, quest, tid, payload["to"])
    finally:
        ctx.conn.close()


def run_task_discard_action(action, quest, tid, payload):
    ctx = _action_context()
    try:
        if action == "discard":
            return task_commands.discard_for_owner(ctx, quest, tid, payload["reason"], payload["force"])
        return task_commands.restore_for_owner(ctx, quest, tid)
    finally:
        ctx.conn.close()


def run_pr_action(action, ref, payload):
    ctx = _action_context()
    try:
        if action == "block":
            return pr_commands.block_external(ctx, ref, payload["reason"])
        if action == "relink":
            return pr_commands.relink_as_human(ctx, ref, payload.get("task"), payload.get("card"))
        if action == "untrack":
            return pr_commands.untrack_as_human(ctx, ref)
        if action == "ack":
            return pr_commands.ack_comments(ctx, ref)
        return pr_commands.unblock_external(ctx, ref)
    finally:
        ctx.conn.close()


def start_migration(migrations, action, payload):
    folder = os.path.expanduser(payload["folder"])
    if "\0" in folder or not os.path.isabs(folder):
        raise GuildError("folder must be an absolute path or start with ~", 1)
    if action == "export":
        work = functools.partial(_run_migrate_export, folder, payload["allow_live"])
        migrations.start("export", action, payload["folder"], [], work)
    elif action == "preview":
        work = functools.partial(_run_migrate_preview, folder, payload["renames"])
        migrations.start("import", action, payload["folder"], payload["renames"], work)
    else:
        work = functools.partial(_run_migrate_import, folder, payload["renames"], payload["confirm"], payload["plan"])
        migrations.start("import", action, payload["folder"], payload["renames"], work)
    return {"ok": True}


def _plan_digest(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _run_migrate_export(folder, allow_live):
    ctx = _action_context()
    try:
        text, exit_code = migrate_commands.export(ctx, folder, allow_live)
    finally:
        ctx.conn.close()
    return text, exit_code == 0, None


def _run_migrate_preview(folder, renames):
    ctx = _action_context()
    try:
        text, exit_code = migrate_import_commands.run(ctx, folder, True, renames, None)
    finally:
        ctx.conn.close()
    return text, exit_code == 0, _plan_digest(text)


def _run_migrate_import(folder, renames, typed, previewed):
    ctx = _action_context()

    def confirm(_shown):
        if _plan_digest(migrate_import_commands.dry_run_text(ctx, folder, renames)) != previewed:
            raise GuildError(_STALE_PLAN, 1)
        return typed

    try:
        text, exit_code = migrate_import_commands.run(ctx, folder, False, renames, confirm)
    finally:
        ctx.conn.close()
    return text, exit_code == 0, None
