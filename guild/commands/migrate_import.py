import os
import sqlite3
from pathlib import Path

from guild import (
    compact,
    config,
    db,
    events,
    migrate_identity,
    migrate_import_report,
    migrate_package,
    migrate_plan,
    migrate_repos,
    paths,
)
from guild.commands import handoff as handoff_commands
from guild.commands import memory as memory_commands
from guild.commands import seed as seed_commands
from guild.errors import GuildError
from guild.migrate_fields import one_line

_CONFIRMATION = "import"
_CHANGED = "the plan changed while you were reading it: nothing was written; run the import again"
_TITLE = "migration import"


def _require_human(ctx, confirm):
    if ctx.session_id is not None:
        raise GuildError("migrate import runs from the human terminal: inside a Claude Code session use --dry-run", 1)
    if confirm is None:
        raise GuildError("migrate import applies only from a terminal that can confirm: use --dry-run here", 1)


def _plan(ctx, package, renames):
    return migrate_plan.build(ctx.conn, config.load_all_projects(ctx.projects_dir), package, renames)


def _require_unchanged(plan, shown):
    if migrate_import_report.render(plan, _TITLE) != shown:
        raise GuildError(_CHANGED, 1)


def _counts(plan):
    memory = sum(len(items["texts"]) for items in plan.memory.values())
    return f"to apply: {len(plan.records)} items, {memory} memory items, {len(plan.fetches)} git fetches"


def _backup(ctx):
    target = paths.data_dir() / f"guild.db.pre-import-{ctx.now.strftime('%Y%m%dT%H%M%S%fZ')}"
    try:
        os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except OSError as error:
        raise GuildError(f"import aborted, the database copy {target} could not be made: {error}", 1) from error
    try:
        compact.copy_database(ctx.conn, target)
    except (sqlite3.Error, OSError) as error:
        target.unlink()
        raise GuildError(f"import aborted, the database copy {target} could not be made: {error}", 1) from error
    return target


def _fetch(fetches):
    failures = []
    for fetch in fetches:
        try:
            migrate_repos.fetch_bundle(fetch.clone, fetch.bundle, fetch.namespace)
        except (GuildError, OSError) as error:
            reason = getattr(error, "message", error)
            failures.append("- " + one_line(f"{fetch.repo} into {fetch.clone}: {reason}"))
    if failures:
        listed = "\n".join(failures)
        raise GuildError(f"the database was not changed, these fetches failed:\n{listed}", 1)


def _record(ctx, party, project, kind, payload):
    events.record(ctx.conn, ctx.now, ctx.origin, party, ctx.session_id, project, kind, "local", payload)


def _write_work(ctx, plan):
    for party in plan.parties:
        seed_commands.seed_party(ctx, party)
    for quest in plan.quests:
        seed_commands.seed_quest(ctx, quest)
    for order in plan.orders:
        payload = {"slug": order["slug"], "after": order["after"]}
        _record(ctx, None, order["project"], "quest.ordered", payload)
    for pr in plan.prs:
        seed_commands.seed_pr(ctx, pr)
    for ask in plan.asks:
        seed_commands.seed_ask(ctx, ask)


def _write_idea(ctx, idea):
    fields = ("id", "title", "description", "requester", "deadline", "project")
    payload = {field: idea[field] for field in fields}
    if idea["uuid"] is None:
        _record(ctx, None, idea["project"], "idea.created", payload)
    else:
        _record(ctx, None, idea["project"], "idea.imported", {**payload, "uuid": idea["uuid"]})
    for party in idea["parties"]:
        _record(ctx, None, idea["project"], "idea.linked", {"id": idea["id"], "party": party})


def _write_dungeon(ctx, dungeon):
    fields = ("slug", "project", "title", "goal", "done_when", "created_by")
    _record(ctx, None, dungeon["project"], "dungeon.added", {field: dungeon[field] for field in fields})
    for item in dungeon["items"]:
        link = {field: item[field] for field in ("kind", "ref", "note", "added_by")}
        _record(ctx, None, dungeon["project"], "dungeon.linked", {"dungeon": dungeon["slug"], **link})
        if item["kind"] == "item" and item["state"] is not None:
            state = {"dungeon": dungeon["slug"], "ref": item["ref"], "state": item["state"]}
            _record(ctx, None, dungeon["project"], "dungeon.item_set", state)


def _write_loot(ctx, entry):
    fields = ("id", "owner_kind", "owner", "project", "kind", "text", "added_by")
    _record(ctx, None, entry["project"], "loot.added", {field: entry[field] for field in fields})
    if entry["state"] != "promised":
        _record(ctx, None, entry["project"], "loot.set", {"id": entry["id"], "state": entry["state"]})


def _write_handoff(ctx, party):
    binding = {"party": party["name"], "project": party["project"], "generation": 1}
    handoff_commands.record_handoff(ctx, binding, party["in_flight"], party["learned"], False, None, party["next"])
    if party["starred"]:
        _record(ctx, party["name"], party["project"], "party.starred", {"party": party["name"]})
    if party["parked"] is not None:
        parked = {"party": party["name"], "reason": party["parked"]}
        _record(ctx, party["name"], party["project"], "party.parked", parked)


def _write_records(ctx, plan):
    _write_work(ctx, plan)
    for idea in plan.ideas:
        _write_idea(ctx, idea)
    for dungeon in plan.dungeons:
        _write_dungeon(ctx, dungeon)
    for entry in plan.loot:
        _write_loot(ctx, entry)
    for party in plan.parties:
        _write_handoff(ctx, party)
    for project, payload in plan.records:
        _record(ctx, None, project, "migration.imported", payload)


def _write(ctx, package, renames, shown, backup):
    created = []
    try:
        with db.writing(ctx.conn):
            try:
                plan = _plan(ctx, package, renames)
                _require_unchanged(plan, shown)
            except GuildError:
                backup.unlink()
                raise
            created = [paths.handoffs_dir() / f"{party['name']}-g1.md" for party in plan.parties]
            _write_records(ctx, plan)
    except BaseException as error:
        for path in created:
            path.unlink(missing_ok=True)
        if isinstance(error, (sqlite3.Error, OSError)):
            message = f"import failed, the database was not changed, the copy from before is {backup}: {error}"
            raise GuildError(message, 1) from error
        raise
    return plan


def _write_party_memory(ctx, state, name, memory):
    for text in memory["texts"]:
        memory_commands.write_item(name, text)
    payload = {
        "uid": f"{memory['uid']}/memory",
        "kind": "memory",
        "old": memory["old"],
        "new": name,
        "digest": memory["digest"],
        "source": one_line(f"{state['origin']} {state['created_at']}"),
    }
    with db.writing(ctx.conn):
        _record(ctx, None, None, "migration.imported", payload)


def _write_memory(ctx, state, planned):
    lacking = []
    for name, memory in planned.items():
        try:
            _write_party_memory(ctx, state, name, memory)
        except (GuildError, sqlite3.Error, OSError) as error:
            lacking.append(f"{name} ({getattr(error, 'message', error)})")
    return lacking


def run(ctx, folder, dry_run, rename_values, confirm):
    if not dry_run:
        _require_human(ctx, confirm)
    renames = migrate_identity.parse_renames(rename_values)
    package = migrate_package.load((Path(ctx.cwd) / Path(folder).expanduser()).resolve())
    plan = _plan(ctx, package, renames)
    if dry_run:
        return migrate_import_report.render(plan, "migration import (dry run, nothing changed)"), 0
    shown = migrate_import_report.render(plan, _TITLE)
    if confirm(f"{shown}\n{_counts(plan)}").strip() != _CONFIRMATION:
        raise GuildError("not confirmed, nothing was written", 1)
    plan = _plan(ctx, package, renames)
    _require_unchanged(plan, shown)
    backup = _backup(ctx) if plan.records else None
    _fetch(plan.fetches)
    lines = []
    if backup is not None:
        lines.append(f"database copy from before the import: {backup}")
        plan = _write(ctx, package, renames, shown, backup)
    lacking = _write_memory(ctx, package.state, plan.memory)
    lines.append(migrate_import_report.render(plan, _TITLE))
    if not lacking:
        return "\n".join(lines), 0
    lines.append(f"memory NOT written for: {one_line(', '.join(lacking))}; run the same import again to finish")
    return "\n".join(lines), 1
