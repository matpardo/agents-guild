import contextlib
import json
import os
from pathlib import Path

from guild import db, events, pii, resume, timeutil
from guild.commands import handoff as handoff_commands
from guild.commands import memory as memory_commands
from guild.commands import party as party_commands
from guild.commands import quest as quest_commands
from guild.errors import GuildError
from guild.ids import next_id

_TASK_KIND_FOR_STATE = {"active": "task.started", "blocked": "task.blocked", "done": "task.done"}
_PARTY_TEXT_KEYS = ("project", "session_name", "goal", "done_when", "reason", "cwd", "permission_mode", "next")
_PARTY_LIST_KEYS = ("memory", "take")
_PARTY_KEYS = ("name", *_PARTY_TEXT_KEYS, *_PARTY_LIST_KEYS)
_SEEDED_IN_FLIGHT = "nothing runs: the party was seeded"
_SEEDED_LEARNED = "none (seeded party)"


@contextlib.contextmanager
def _naming_party(name):
    try:
        yield
    except GuildError as error:
        raise GuildError("seed party '{}': {}".format(name, error.message), error.exit_code) from error


def _require_party_shape(party):
    unknown = sorted(set(party) - set(_PARTY_KEYS))
    if unknown:
        raise GuildError("unknown key '{}'".format("', '".join(unknown)), 1)
    for key in _PARTY_TEXT_KEYS:
        if party.get(key) is not None and not isinstance(party[key], str):
            raise GuildError("{} must be a string".format(key), 1)
    for key in _PARTY_LIST_KEYS:
        value = party.get(key)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            raise GuildError("{} must be a list of non-empty strings".format(key), 1)


def _require_location(party):
    cwd, permission_mode = party.get("cwd"), party.get("permission_mode")
    if cwd is not None and not (os.path.isabs(cwd) and os.path.isdir(cwd)):
        raise GuildError("cwd must be an absolute path of an existing directory", 1)
    if permission_mode is None:
        return
    if cwd is None:
        raise GuildError("permission_mode needs cwd", 1)
    if permission_mode not in resume.CARRIED_PERMISSION_MODES:
        raise GuildError(
            "permission_mode must be one of {}".format(", ".join(resume.CARRIED_PERMISSION_MODES)),
            1,
        )


def _require_texts(ctx, party):
    project = party.get("project")
    for key in ("goal", "done_when"):
        if party.get(key) is not None:
            party_commands.validate_goal_field(party[key], key, ctx.projects_dir, project)
    reason = party.get("reason")
    if reason is not None:
        if not reason.strip():
            raise GuildError("reason must not be empty", 1)
        patterns = pii.project_patterns(ctx.projects_dir, project)
        pii.validate_field(reason, "reason", pii.REASON_MAX_LENGTH, patterns)
    next_step = party.get("next")
    if next_step is not None:
        handoff_commands.require_next_line(next_step)
        patterns = pii.project_patterns(ctx.projects_dir, project)
        pii.validate_field(next_step, "next", pii.REASON_MAX_LENGTH, patterns)
    if party.get("memory"):
        patterns = pii.project_patterns(ctx.projects_dir, project)
        for item in party["memory"]:
            pii.validate_field(item, "memory", pii.MEMORY_ITEM_MAX_LENGTH, patterns)


def _validate_party(ctx, party, seen_names):
    if not isinstance(party, dict) or not isinstance(party.get("name"), str):
        raise GuildError("every seed party must be an object with a string 'name'", 1)
    name = party["name"]
    with _naming_party(name):
        _require_party_shape(party)
        party_commands.require_new_name(ctx.conn, name)
        if name in seen_names:
            raise GuildError("name is repeated in the file", 1)
        _require_location(party)
        _require_texts(ctx, party)
        if party.get("memory") and memory_commands.list_items(name):
            raise GuildError("memory files already exist for this name", 1)
    seen_names.add(name)


def _stripped(value):
    return None if value is None else value.strip()


def seed_party(ctx, party):
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        party["name"],
        None,
        party.get("project"),
        "party.started",
        "local",
        {
            "party": party["name"],
            "session_name": party.get("session_name"),
            "reason": party.get("reason"),
            "goal": _stripped(party.get("goal")),
            "done_when": _stripped(party.get("done_when")),
        },
    )
    if party.get("cwd") is not None:
        party_commands.record_location(
            ctx, party["name"], party.get("project"), 1, None, party.get("permission_mode"), party["cwd"]
        )


def _seed_takes(ctx, party):
    with _naming_party(party["name"]):
        for slug in party.get("take") or []:
            quest_commands.take_open(ctx, slug, party["name"], party.get("project"))


def _seed_handoff(ctx, party):
    if party.get("next") is None:
        return
    binding = {"party": party["name"], "project": party.get("project"), "generation": 1}
    handoff_commands.record_handoff(
        ctx, binding, _SEEDED_IN_FLIGHT, _SEEDED_LEARNED, False, None, party["next"].strip()
    )


def _seed_memory(party):
    for item in party.get("memory") or []:
        memory_commands.write_item(party["name"], item)


def seed_quest(ctx, quest):
    tasks = quest.get("tasks", [])
    task_entries = [
        {"tid": task["tid"], "title": task.get("title", task["tid"])} for task in tasks if not task.get("no_sdd")
    ]
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        quest["party"],
        None,
        quest.get("project"),
        "quest.added",
        "local",
        {
            "slug": quest["slug"],
            "project": quest.get("project"),
            "party": quest["party"],
            "epic": quest.get("epic"),
            "title": quest["title"],
            "tasks": task_entries,
            "left_by": quest.get("left_by"),
        },
    )
    for task in tasks:
        if task.get("no_sdd"):
            added = {
                "quest": quest["slug"],
                "tid": task["tid"],
                "title": task.get("title", task["tid"]),
                "no_sdd": True,
            }
            events.record(
                ctx.conn, ctx.now, ctx.origin, quest["party"], None, quest.get("project"), "task.added", "local", added
            )
        state = task.get("state", "queued")
        if state == "queued":
            continue
        kind = _TASK_KIND_FOR_STATE.get(state)
        if kind is None:
            raise GuildError("invalid seed task state '{}'".format(state), 1)
        payload = {"quest": quest["slug"], "tid": task["tid"]}
        if kind == "task.blocked":
            payload["reason"] = task.get("reason", "")
        else:
            payload["summary"] = task.get("summary")
        events.record(ctx.conn, ctx.now, ctx.origin, quest["party"], None, quest.get("project"), kind, "local", payload)


def seed_pr(ctx, pr):
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        pr["party"],
        None,
        pr.get("project"),
        "pr.tracked",
        "guild",
        {
            "repo": pr["repo"],
            "number": pr["number"],
            "party": pr["party"],
            "task_quest": pr.get("task_quest"),
            "task_tid": pr.get("task_tid"),
            "card": pr.get("card"),
            "what": pr["what"],
            "waits": pr.get("waits"),
            "lifecycle": pr.get("lifecycle", "draft"),
            "needs_ask_answer": pr.get("needs_ask_answer", False),
            "needs_human_pr_review": pr.get("needs_human_pr_review", False),
            "fixes_main": pr.get("fixes_main", False),
            "fixes_flaky": pr.get("fixes_flaky", False),
            "branch": pr.get("branch"),
            "title": pr.get("title"),
            "gh_state": pr.get("gh_state"),
            "gh_draft": pr.get("gh_draft"),
            "seeded": 1,
        },
    )
    if pr.get("blocked_external") is not None:
        blocked = {
            "repo": pr["repo"],
            "number": pr["number"],
            "lifecycle": pr.get("lifecycle", "draft"),
            "waits": pr.get("waits"),
            "blocked_external": pr["blocked_external"],
        }
        events.record(ctx.conn, ctx.now, ctx.origin, pr["party"], None, pr.get("project"), "pr.set", "guild", blocked)


def seed_ask(ctx, ask):
    ask_id = next_id(ctx.conn, "asks")
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        ask["party"],
        None,
        ask.get("project"),
        "ask.created",
        "local",
        {
            "id": ask_id,
            "party": ask["party"],
            "question": ask["question"],
            "context": ask.get("context", ""),
            "refs": ask.get("refs", []),
            "options": ask.get("options", []),
            "recommend": ask.get("recommend"),
        },
    )


def _seed_notice(ctx, notice):
    notice_id = next_id(ctx.conn, "notices")
    expires_at = timeutil.expires_at_iso(ctx.now, notice["ttl"])
    events.record(
        ctx.conn,
        ctx.now,
        ctx.origin,
        notice.get("party"),
        None,
        notice.get("project"),
        "notice.created",
        "guild",
        {
            "id": notice_id,
            "party": notice.get("party"),
            "scope": notice["scope"],
            "text": notice["text"],
            "until_condition": notice.get("until"),
            "expires_at": expires_at,
            "announces": notice.get("announces"),
        },
    )


def run(ctx, file_path):
    path = Path(file_path)
    if not path.is_file():
        raise GuildError("seed file '{}' does not exist".format(file_path), 1)
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise GuildError("invalid JSON in '{}': {}".format(file_path, error), 1) from error
    with db.writing(ctx.conn):
        parties = data.get("parties", [])
        seen_names = set()
        for party in parties:
            _validate_party(ctx, party, seen_names)
        for party in parties:
            seed_party(ctx, party)
        for quest in data.get("quests", []):
            seed_quest(ctx, quest)
        for party in parties:
            _seed_takes(ctx, party)
        for pr in data.get("prs", []):
            seed_pr(ctx, pr)
        for ask in data.get("asks", []):
            seed_ask(ctx, ask)
        for notice in data.get("notices", []):
            _seed_notice(ctx, notice)
        for party in parties:
            _seed_handoff(ctx, party)
        for party in parties:
            _seed_memory(party)
    return "seed '{}' loaded".format(file_path)
