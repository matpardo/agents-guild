import json
import shlex

from guild import (
    ask_share,
    config,
    ctx_pressure,
    dungeon_tree,
    final_report,
    health_jobs,
    ideas,
    identity,
    links,
    localbase,
    merge_queue,
    notices,
    officer,
    outputs,
    party_progress,
    party_status,
    party_waits,
    party_windows,
    paths,
    pii,
    pr_asks,
    raid_members,
    resume,
    sanitize,
    session_info,
    session_status,
    solo_channel,
    solo_players,
    timeutil,
    tmux_windows,
    triage,
    version,
    work_dungeon,
    work_queue,
)
from guild.commands import base_pause as base_pause_commands
from guild.commands import board_activity, project_status, quest_board
from guild.commands import brief as brief_commands
from guild.commands import claim as claim_commands
from guild.commands import drift as drift_commands
from guild.commands import idea as idea_commands
from guild.commands import memory as memory_commands
from guild.commands import merge_queue as merge_queue_commands
from guild.commands import notice as notice_commands
from guild.commands import officer as officer_commands
from guild.commands import party_recap as party_recap_commands
from guild.commands import quest as quest_commands
from guild.commands import raid as raid_commands
from guild.commands import realm as realm_commands
from guild.commands import triage as triage_commands
from guild.errors import GuildError
from guild.realm import clientconfig

_ANSWERED_PAGE_SIZE = 10


def visible_waits(pr_row):
    if pr_row["lifecycle"] in ("merged", "closed"):
        return None
    return pr_row["waits"]


def _pr_ref_blocked(conn, ref):
    repo, number = ref[len("pr:") :].rsplit("#", 1)
    row = conn.execute("SELECT lifecycle FROM prs WHERE repo = ? AND number = ?", (repo, int(number))).fetchone()
    if row is None:
        return True
    return row["lifecycle"] not in ("merged", "closed")


def _task_ref_blocked(conn, ref):
    quest, tid = ref[len("task:") :].split("/", 1)
    row = conn.execute("SELECT state FROM quest_tasks WHERE quest = ? AND tid = ?", (quest, tid)).fetchone()
    if row is None:
        return True
    return row["state"] not in ("done", "discarded")


def blocked_ref_count(conn, ref_list):
    count = 0
    for ref in ref_list:
        if ref.startswith("card:"):
            continue
        blocked = _pr_ref_blocked(conn, ref) if ref.startswith("pr:") else _task_ref_blocked(conn, ref)
        if blocked:
            count += 1
    return count


def ask_dates(row):
    return timeutil.dates_label(row["created_at"], row["answered_at"])


def sorted_open_asks(conn, party_names):
    rows = conn.execute("SELECT * FROM asks WHERE state = 'open' ORDER BY id ASC").fetchall()
    if party_names is not None:
        rows = [row for row in rows if row["party"] in party_names]
    return rows


def all_ask_rows(conn, party, since_cutoff):
    rows = conn.execute("SELECT * FROM asks ORDER BY id ASC").fetchall()
    if party is not None:
        rows = [row for row in rows if row["party"] == party]
    if since_cutoff is not None:
        rows = [row for row in rows if timeutil.from_iso(row["created_at"]) >= since_cutoff]
    return rows


def _answered_ask_rows(conn, party, since_cutoff):
    rows = [row for row in all_ask_rows(conn, party, since_cutoff) if row["state"] == "answered"]
    return sorted(rows, key=lambda row: (row["answered_at"] or "", row["id"]), reverse=True)


def check_party_known(conn, party):
    if party is None:
        return
    if conn.execute("SELECT name FROM parties WHERE name = ?", (party,)).fetchone() is None:
        raise GuildError("unknown party '{}'".format(party), 1)


def answered_page(conn, party, since_cutoff, page):
    check_party_known(conn, party)
    rows = _answered_ask_rows(conn, party, since_cutoff)
    if not rows:
        return [], 0, 0
    page_count = -(-len(rows) // _ANSWERED_PAGE_SIZE)
    if page < 1 or page > page_count:
        raise GuildError("page {} out of range, 1-{}".format(page, page_count), 1)
    start = (page - 1) * _ANSWERED_PAGE_SIZE
    return rows[start : start + _ANSWERED_PAGE_SIZE], len(rows), page_count


def answered_asks_model(conn, page):
    page_rows, total, page_count = answered_page(conn, None, None, page)
    return {
        "page": page,
        "page_count": page_count,
        "total": total,
        "asks": [_answered_ask_model(row) for row in page_rows],
    }


def _answered_ask_model(row):
    return {
        "id": row["id"],
        "party": row["party"],
        "question": sanitize.strip_control_sequences(row["question"]),
        "answer": optional_text(row["answer"]),
        "answered_at": row["answered_at"],
        "dates": ask_dates(row),
        "share": _share_model(row),
    }


def notice_flagged(row):
    author = identity.notice_author(row["party"], bool(row["unbound"]), bool(row["system"]))
    return author != identity.HUMAN_LABEL and pii.looks_instruction_like(row["text"])


def row_dates(row):
    return timeutil.dates_label(row["created_at"], row["updated_at"])


def open_task_rows(conn, quest_slug):
    return conn.execute(
        "SELECT * FROM quest_tasks WHERE quest = ? AND state NOT IN ('done', 'discarded') ORDER BY tid ASC",
        (quest_slug,),
    ).fetchall()


def close_blockers(ctx, quest_row):
    if quest_row["epic"] is None:
        return None
    if open_task_rows(ctx.conn, quest_row["slug"]):
        return None
    has_tasks = ctx.conn.execute("SELECT 1 FROM quest_tasks WHERE quest = ? LIMIT 1", (quest_row["slug"],)).fetchone()
    if has_tasks is None:
        return None
    split = drift_commands.epic_findings_by_owner(ctx.conn, quest_row["project"], quest_row["epic"], quest_row["party"])
    if not split["own"] and not split["foreign"]:
        return None
    return split


def followup_models(conn, party):
    return [
        {
            "slug": row["slug"],
            "title": sanitize.strip_control_sequences(row["title"]),
            "state": final_report.left_quest_state(row),
        }
        for row in final_report.left_quests(conn, party)
    ]


def _finished_with_task(ctx, pr_row):
    if pr_row["lifecycle"] not in ("merged", "closed"):
        return False
    task_row = ctx.conn.execute(
        "SELECT state FROM quest_tasks WHERE quest = ? AND tid = ?",
        (pr_row["task_quest"], pr_row["task_tid"]),
    ).fetchone()
    return task_row is None or task_row["state"] in ("done", "discarded")


def _visible_task_keys(ctx, quests):
    keys = set()
    for quest_row in quests:
        rows = ctx.conn.execute(
            "SELECT tid FROM quest_tasks WHERE quest = ? AND state IN ('active', 'blocked')",
            (quest_row["slug"],),
        ).fetchall()
        keys.update((quest_row["slug"], row["tid"]) for row in rows)
    return keys


def leader_session_name(conn, party_name):
    leader = conn.execute(
        "SELECT session_name FROM leaders WHERE party = ? ORDER BY generation DESC LIMIT 1",
        (party_name,),
    ).fetchone()
    if leader is None:
        return None
    return leader["session_name"]


def party_dates(conn, party_row):
    row = conn.execute(
        "SELECT started_at FROM leaders WHERE party = ? AND generation = 1", (party_row["name"],)
    ).fetchone()
    if row is None:
        return None
    return timeutil.dates_label(row["started_at"], party_row["updated_at"])


def party_pr_rows(conn, party_name):
    return conn.execute(
        pr_asks.PRS_WITH_ASK_SQL + " WHERE party = ? ORDER BY repo ASC, number ASC", (party_name,)
    ).fetchall()


def group_prs_by_task(pr_rows):
    result = {}
    for pr_row in pr_rows:
        result.setdefault((pr_row["task_quest"], pr_row["task_tid"]), []).append(pr_row)
    return result


def active_quests(conn, party_name):
    return conn.execute(
        "SELECT * FROM quests WHERE party = ? AND state = 'active' ORDER BY slug ASC", (party_name,)
    ).fetchall()


def orphan_pr_rows(ctx, quests, pr_rows):
    visible_keys = _visible_task_keys(ctx, quests)
    return [
        pr_row
        for pr_row in pr_rows
        if (pr_row["task_quest"], pr_row["task_tid"]) not in visible_keys and not _finished_with_task(ctx, pr_row)
    ]


def party_claims(ctx, party_name):
    return [row for row in claim_commands.list_claims(ctx.conn, ctx.now) if row["party"] == party_name]


def ctx_model(ctx, party_row, project_config):
    return ctx_pressure.for_party(ctx, party_row, config.load_global(paths.global_config_path()), project_config)


def resume_command(ctx, party_row):
    if party_row["state"] != "awaiting-leader":
        return None
    leader = ctx.conn.execute(
        "SELECT cwd, permission_mode FROM leaders WHERE party = ? AND generation = ?",
        (party_row["name"], party_row["generation"]),
    ).fetchone()
    command = resume.fresh_command(
        party_row["name"],
        party_row["generation"] + 1,
        None,
        None if leader is None else leader["permission_mode"],
        resume.RESUME_PROMPT,
    )
    if leader is None or leader["cwd"] is None:
        return command
    return "cd {} && {}".format(shlex.quote(leader["cwd"]), command)


def party_caps(ctx, party_row, project_config):
    if project_config is None:
        return None
    status = work_queue.cap_status(ctx.conn, ctx.projects_dir, party_row["name"], party_row["project"])
    return {"open": status["party_open"], "cap": status["party_cap"], "wait": status["party_wait"]}


def project_models(ctx, party_rows, projects_by_name):
    models = []
    seen = set()
    for party_row in party_rows:
        project = party_row["project"]
        if project is None or project in seen or project not in projects_by_name:
            continue
        seen.add(project)
        caps = work_queue.cap_status(ctx.conn, ctx.projects_dir, party_row["name"], project)
        models.append(project_status.project_model(ctx, project, caps))
    return sorted(models, key=lambda model: model["name"])


def _fetched_label(ctx, fetched_at):
    if fetched_at is None:
        return "never fetched"
    return "fetched {} ago".format(timeutil.age_label(ctx.now, fetched_at))


def _drift_text(entry):
    if not entry["behind"] and not entry["ahead"]:
        return "up to date"
    parts = ["{} behind".format(entry["behind"])]
    if entry["ahead"]:
        parts.append("{} ahead".format(entry["ahead"]))
    return ", ".join(parts)


def _drift_line(ctx, entry, paused):
    if paused:
        return "{}: paused".format(entry["repo"])
    if entry["base"] is None:
        return "{}: {}".format(entry["repo"], entry["error"])
    if entry["error"] is not None:
        return "{} {}: {}".format(entry["repo"], entry["base"], entry["error"])
    return "{} {}: {} ({})".format(
        entry["repo"], entry["base"], _drift_text(entry), _fetched_label(ctx, entry["fetched_at"])
    )


def bases_model(ctx, projects):
    paused = base_pause_commands.paused_repos(ctx.conn)
    return [
        {
            "repo": entry["repo"],
            "base": entry["base"],
            "behind": entry["behind"],
            "ahead": entry["ahead"],
            "paused": entry["repo"] in paused,
            "warn": entry["repo"] not in paused and (entry["error"] is not None or entry["behind"] > 0),
            "text": _drift_line(ctx, entry, entry["repo"] in paused),
        }
        for project in projects
        for entry in localbase.base_drift(project)
    ]


def party_stopped_without_report(ctx, party_row):
    return party_row["state"] == "active" and not party_status.has_live_leader(ctx, party_row)


def party_stale_generation_live(ctx, party_row):
    rows = ctx.conn.execute(
        "SELECT session_id FROM leaders WHERE party = ? AND generation < ? AND session_id IS NOT ?",
        (party_row["name"], party_row["generation"], party_row["leader_session_id"]),
    ).fetchall()
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    return any(row["session_id"] in live_ids for row in rows)


def adventurer_rows(conn):
    return conn.execute("SELECT * FROM adventurers WHERE state IN ('active', 'done') ORDER BY id DESC").fetchall()


def adventurer_pr_rows(conn, adventurer_id):
    return conn.execute(
        pr_asks.PRS_WITH_ASK_SQL + " WHERE adventurer = ? ORDER BY repo ASC, number ASC", (adventurer_id,)
    ).fetchall()


def _solo_ready_model(entry):
    return {
        "ref": entry["ref"],
        "title": entry["title"],
        "url": entry["url"],
        "party": None,
        "from": entry["name"],
        "scope": None,
        "scopes": [],
        "review_first": False,
        "checks": "",
        "notes": [],
    }


def optional_text(value):
    if not value:
        return None
    return sanitize.strip_control_sequences(value)


def _pr_model(ctx, repo_clones, pr_row, project_config):
    card = optional_text(pr_row["card"])
    return {
        "repo": pr_row["repo"],
        "number": pr_row["number"],
        "lifecycle": pr_row["lifecycle"],
        "needs_ask_answer": pr_asks.needs_answer(pr_row),
        "ask_id": pr_row["open_ask_id"],
        "needs_human_pr_review": bool(pr_row["needs_human_pr_review"]),
        "fixes_main": bool(pr_row["fixes_main"]),
        "fixes_flaky": bool(pr_row["fixes_flaky"]),
        "blocked_external": optional_text(pr_row["blocked_external"]),
        "party": pr_row["party"],
        "checks_failing": pr_row["checks_failing"] or 0,
        "checks_passing": pr_row["checks_passing"] or 0,
        "checks_pending": pr_row["checks_pending"] or 0,
        "what": sanitize.strip_control_sequences(pr_row["what"]),
        "waits": optional_text(visible_waits(pr_row)),
        "branch": optional_text(pr_row["branch"]),
        "base_branch": optional_text(pr_row["base_branch"]),
        "behind": localbase.behind_label(repo_clones, pr_row),
        "review_reasons": merge_queue.review_reasons(
            pr_row["mergeable"], pr_row["review_decision"], pr_row["unresolved_threads"], pr_row["merge_state"]
        ),
        "card": card,
        "card_url": links.card_url(project_config, card),
        "dates": timeutil.dates_label(pr_row["tracked_at"], pr_row["last_activity_at"]),
        "url": links.pr_url(pr_row["repo"], pr_row["number"]),
    }


def _task_card_key(conn, project, epic, tid):
    if project is None or epic is None:
        return None
    row = conn.execute(
        "SELECT jira_key FROM tasks WHERE project = ? AND epic = ? AND tid = ?",
        (project, epic, tid),
    ).fetchone()
    if row is None:
        return None
    return row["jira_key"]


def _share_model(row):
    return {"text": ask_share.text(row), "html": ask_share.html(row)}


def _ask_model(conn, row):
    ref_list = json.loads(row["refs"])
    return {
        "id": row["id"],
        "party": row["party"],
        "question": sanitize.strip_control_sequences(row["question"]),
        "context": sanitize.strip_control_sequences(row["context"]),
        "options": json.loads(row["options"]),
        "recommend": optional_text(row["recommend"]),
        "refs": ref_list,
        "blocked": blocked_ref_count(conn, ref_list),
        "total_refs": len(ref_list),
        "created_at": row["created_at"],
        "state": row["state"],
        "answer": optional_text(row["answer"]),
        "answered_at": row["answered_at"],
        "dates": ask_dates(row),
        "share": _share_model(row),
    }


def _notice_model(ctx, row):
    return {
        "id": row["id"],
        "party": row["party"],
        "author": identity.notice_author(row["party"], bool(row["unbound"]), bool(row["system"])),
        "scope": row["scope"],
        "text": sanitize.strip_control_sequences(row["text"]),
        "issued_at": row["created_at"],
        "issued": timeutil.issued_label(row["created_at"]),
        "expires_at": row["expires_at"],
        "time_left": timeutil.time_left_label(ctx.now, row["expires_at"]),
        "seen": not notice_commands.is_new(row),
        "flagged": notice_flagged(row),
    }


def _idea_model(ctx, row):
    return {
        "id": row["id"],
        "title": sanitize.strip_control_sequences(row["title"]),
        "description": sanitize.strip_control_sequences(row["description"]),
        "requester": row["requester"],
        "deadline": row["deadline"],
        "project": row["project"],
        "exported_to": row["exported_to"],
        "dates": timeutil.dates_label(row["created_at"], row["updated_at"]),
        "overdue": idea_commands.is_overdue(ctx.now, row["deadline"]),
        "parties": [
            {"name": party["name"], "state": party["state"], "has_prs": bool(party["has_prs"])}
            for party in idea_commands.linked_parties(ctx, row["id"])
        ],
        "adventurers": [
            {"id": adventurer["id"], "state": adventurer["state"], "has_prs": bool(adventurer["has_prs"])}
            for adventurer in idea_commands.linked_adventurers(ctx, row["id"])
        ],
    }


def outputs_model(project, owner):
    if project is None:
        return {"dir": None, "files": []}
    directory = outputs.owner_dir(outputs.base_dir(), project, owner)
    return {"dir": str(directory), "files": outputs.files(directory)}


def _adventurer_model(ctx, repo_clones, row, live_ids, projects_by_name):
    project_config = projects_by_name.get(row["project"])
    return {
        "id": row["id"],
        "project": row["project"],
        "job": sanitize.strip_control_sequences(row["job"]),
        "task": row["task"],
        "state": row["state"],
        "pending": optional_text(row["pending"]),
        "reason": optional_text(row["reason"]),
        "dates": timeutil.dates_label(row["started_at"], row["done_at"]),
        "live": row["session_id"] in live_ids,
        "stopped_without_report": session_info.adventurer_stopped(row, live_ids),
        "revivable": session_info.adventurer_revivable(row, live_ids),
        "ideas": [
            {"id": idea["id"], "title": sanitize.strip_control_sequences(idea["title"])}
            for idea in ideas.linked_ideas_for_adventurer(ctx, row["id"])
        ],
        "prs": [
            _pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in adventurer_pr_rows(ctx.conn, row["id"])
        ],
        "outputs": outputs_model(row["project"], outputs.adventurer_owner(row["id"])),
    }


def _memory_item_model(item):
    return {
        "id": item["id"],
        "party": item["party"],
        "text": item["text"],
        "flagged": memory_commands.flagged(item["text"]),
        "fits_session": item["fits_session"],
    }


def _task_model(ctx, repo_clones, project, epic, task_row, task_prs, project_config):
    key = _task_card_key(ctx.conn, project, epic, task_row["tid"])
    return {
        "tid": task_row["tid"],
        "title": sanitize.strip_control_sequences(task_row["title"]),
        "state": task_row["state"],
        "no_sdd": bool(task_row["no_sdd"]),
        "dates": row_dates(task_row),
        "summary": optional_text(task_row["summary"]),
        "blocked_reason": optional_text(task_row["blocked_reason"]),
        "card_url": links.card_url(project_config, key),
        "prs": [_pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in task_prs],
    }


def _move_targets(conn, quest_row):
    rows = conn.execute(
        "SELECT slug, party FROM quests WHERE state = 'active' AND project = ? AND slug != ?"
        " AND epic IS ? ORDER BY slug ASC",
        (quest_row["project"], quest_row["slug"], quest_row["epic"]),
    ).fetchall()
    return [{"slug": row["slug"], "open": row["party"] is None} for row in rows]


def _discarded_models(conn, quest_slug):
    rows = conn.execute(
        "SELECT tid, title, discarded_reason, discarded_by, discarded_at FROM quest_tasks"
        " WHERE quest = ? AND state = 'discarded' ORDER BY tid ASC",
        (quest_slug,),
    ).fetchall()
    return [
        {
            "tid": row["tid"],
            "title": sanitize.strip_control_sequences(row["title"]),
            "reason": sanitize.strip_control_sequences(row["discarded_reason"]),
            "by": row["discarded_by"],
            "at": row["discarded_at"],
        }
        for row in rows
    ]


def _quest_model(ctx, repo_clones, project, quest_row, prs_by_task, project_config, sibling_slugs):
    task_rows = open_task_rows(ctx.conn, quest_row["slug"])
    tasks = [
        _task_model(
            ctx,
            repo_clones,
            project,
            quest_row["epic"],
            task_row,
            prs_by_task.get((quest_row["slug"], task_row["tid"]), []),
            project_config,
        )
        for task_row in task_rows
    ]
    return {
        "slug": quest_row["slug"],
        "title": sanitize.strip_control_sequences(quest_row["title"]),
        "dates": row_dates(quest_row),
        "move_targets": _move_targets(ctx.conn, quest_row),
        "close_blockers": close_blockers(ctx, quest_row),
        "releasable": not quest_commands.release_blockers(ctx, quest_row),
        "after": quest_row["after"],
        "order_options": [slug for slug in sibling_slugs if slug != quest_row["slug"]],
        "tasks": tasks,
        "discarded": _discarded_models(ctx.conn, quest_row["slug"]),
    }


def _status_model(ctx, party_row):
    status = party_status.derive(ctx, party_row)
    detail = status["detail"]
    return {
        "name": status["status"],
        "since": status["since"],
        "detail": optional_text(detail),
        "label": party_status.label(ctx, status),
    }


def _blocked_model(ctx, row):
    status = {"status": "waiting-permission", "since": row["since"], "detail": row["detail"]}
    return {
        "party": row["party"],
        "wait": "permission",
        "since": row["since"],
        "detail": optional_text(row["detail"]),
        "label": party_status.label(ctx, status),
    }


def _party_drift_model(ctx, party_row):
    findings = drift_commands.party_findings(ctx.conn, party_row["project"], party_row["name"])
    return {
        "findings": findings[: brief_commands.DRIFT_BRIEF_CAP],
        "more": max(0, len(findings) - brief_commands.DRIFT_BRIEF_CAP),
    }


def _party_model(ctx, repo_clones, party_row, project_config, panes):
    pr_rows = party_pr_rows(ctx.conn, party_row["name"])
    prs_by_task = group_prs_by_task(pr_rows)
    quests = active_quests(ctx.conn, party_row["name"])
    quest_models = [
        _quest_model(
            ctx,
            repo_clones,
            party_row["project"],
            quest_row,
            prs_by_task,
            project_config,
            [row["slug"] for row in quests],
        )
        for quest_row in quests
    ]
    orphan_prs = orphan_pr_rows(ctx, quests, pr_rows)
    claims = party_claims(ctx, party_row["name"])
    raids = raid_members.member_raids(ctx.conn, ctx.now, party_row["name"])
    return {
        "name": party_row["name"],
        "state": party_row["state"],
        "generation": party_row["generation"],
        "reason": optional_text(party_row["reason"]),
        "goal": optional_text(party_row["goal"]),
        "done_when": optional_text(party_row["done_when"]),
        "parked": optional_text(party_row["parked"]),
        "starred": bool(party_row["starred"]),
        "keep": officer.keep_for(ctx.conn, ctx.now, party_row["name"]),
        "from_adventurer": party_row["from_adventurer"],
        "dates": party_dates(ctx.conn, party_row),
        "status": _status_model(ctx, party_row),
        "remaining": party_progress.remaining(ctx.conn, party_row["name"]),
        "quest_order": party_progress.quest_order(ctx.conn, party_row["name"]),
        "work": work_dungeon.for_party(ctx.conn, party_row["name"]),
        "waits": party_waits.for_party(ctx, party_row),
        "recap": party_recap_commands.model(ctx, repo_clones, party_row),
        "drift": _party_drift_model(ctx, party_row),
        "ctx": ctx_model(ctx, party_row, project_config),
        "caps": party_caps(ctx, party_row, project_config),
        "resume_command": resume_command(ctx, party_row),
        "leader_session_name": leader_session_name(ctx.conn, party_row["name"]),
        "leader_session_id": party_row["leader_session_id"],
        "has_live_leader": party_status.has_live_leader(ctx, party_row),
        "revivable": party_status.revivable(ctx, party_row),
        "stopped_without_report": party_stopped_without_report(ctx, party_row),
        "stale_generation_live": party_stale_generation_live(ctx, party_row),
        "tmux_windows": party_windows.for_party(ctx.conn, ctx.sessions_dir, party_row, panes),
        "quests": quest_models,
        "ideas": [
            {"id": row["id"], "title": sanitize.strip_control_sequences(row["title"])}
            for row in ideas.linked_ideas(ctx, party_row["name"])
        ],
        "followups": followup_models(ctx.conn, party_row["name"]),
        "outputs": outputs_model(party_row["project"], party_row["name"]),
        "prs": [_pr_model(ctx, repo_clones, pr_row, project_config) for pr_row in orphan_prs],
        "raids": [
            {
                "raid": row["raid"],
                "expires_at": row["expires_at"],
                "paused": raid_commands.is_paused(ctx.conn, row["raid"]),
            }
            for row in raids
        ],
        "claims": [{"area": row["area"], "expires_at": row["expires_at"], "dates": row_dates(row)} for row in claims],
        "daily_tasks": board_activity.daily_tasks(ctx.conn, ctx.now, party_row["name"]),
        "blocked_groups": party_progress.blocked_groups(ctx.conn, party_row["name"]),
    }


def _raid_model(conn, raid_name, members):
    return {
        "name": raid_name,
        "members": [row["party"] for row in members],
        "paused": raid_commands.is_paused(conn, raid_name),
    }


def _raid_models(conn, now):
    grouped = raid_commands.active_raids_grouped(conn, now)
    return [_raid_model(conn, raid_name, grouped[raid_name]) for raid_name in sorted(grouped)]


def _realm_model():
    if not clientconfig.exists():
        return None
    inbox = realm_commands.cached_inbox()
    try:
        return dict(realm_commands.cached_status_model(), inbox=inbox)
    except GuildError:
        return {"fetched_at": None, "realm": None, "guilds": [], "dropped": 0, "inbox": inbox}


def board_model(ctx, tmux):
    panes = tmux_windows.pane_targets(tmux)
    party_rows = sorted(
        ctx.conn.execute("SELECT * FROM parties WHERE state != 'closed' ORDER BY name ASC").fetchall(),
        key=lambda row: party_recap_commands.board_order_key(ctx, row),
    )
    projects_by_name = {project["name"]: project for project in config.load_all_projects(ctx.projects_dir)}
    dungeon_models = dungeon_tree.cached_models(ctx.conn, projects_by_name)
    repo_clones = localbase.repo_clones(projects_by_name.values())
    ask_rows = sorted_open_asks(ctx.conn, None)
    notice_rows = notices.active_notices(ctx.conn, ctx.now)
    project_names = sorted({row["project"] for row in party_rows if row["project"] is not None})
    live_party_names = {row["name"] for row in party_rows}
    live_ids = session_info.live_session_ids(ctx.sessions_dir)
    scopes = merge_queue_commands.board_scopes(ctx.conn, ctx.now, live_party_names)
    ready_for_you = merge_queue_commands.ready_for_you(
        ctx.conn, ctx.projects_dir, scopes + merge_queue_commands.fixes_main_scopes(ctx.conn)
    ) + [_solo_ready_model(entry) for entry in solo_players.ready_to_merge(ctx.conn, projects_by_name)]
    ask_models = [_ask_model(ctx.conn, row) for row in ask_rows]
    party_models = [
        _party_model(ctx, repo_clones, party_row, projects_by_name.get(party_row["project"]), panes)
        for party_row in party_rows
    ]
    return {
        "generated_at": timeutil.to_iso(ctx.now),
        "asks": ask_models,
        "notices": [_notice_model(ctx, row) for row in notice_rows],
        "new_notice_count": notice_commands.count_new(notice_rows),
        "ideas": [_idea_model(ctx, row) for row in idea_commands.sorted_rows(ctx, None, False)],
        "exported_ideas": [_idea_model(ctx, row) for row in idea_commands.sorted_rows(ctx, None, True)],
        "adventurers": [
            _adventurer_model(ctx, repo_clones, row, live_ids, projects_by_name) for row in adventurer_rows(ctx.conn)
        ],
        "health_jobs": health_jobs.models(ctx, projects_by_name),
        "solo_players": solo_players.models(ctx.conn, ctx.now, projects_by_name, live_ids),
        "solo_channel": solo_channel.latest(ctx.conn, projects_by_name, None, solo_channel.BOARD_LIMIT),
        "memory": [
            _memory_item_model(item) for item in memory_commands.all_items(None) if item["party"] in live_party_names
        ],
        "guild_activity": board_activity.guild_activity(ctx),
        "parties": party_models,
        "blocked": [_blocked_model(ctx, row) for row in session_status.blocked_rows(ctx.conn, None)],
        "drift": [drift_commands.board_findings(ctx, project_name) for project_name in project_names],
        "raids": _raid_models(ctx.conn, ctx.now),
        "merge_queues": merge_queue_commands.board_models(ctx.projects_dir, ctx.now, scopes),
        "ready_for_you": ready_for_you,
        "ready_for_review": merge_queue_commands.ready_for_review(
            ctx.conn, ctx.projects_dir, {item["ref"] for item in ready_for_you}
        ),
        "solo_pending": solo_players.needs_human(ctx.conn, ctx.now, projects_by_name, live_ids),
        "projects": project_models(ctx, party_rows, projects_by_name),
        "bases": bases_model(ctx, [projects_by_name[name] for name in sorted(projects_by_name)]),
        "project_names": sorted(projects_by_name),
        "quest_boards": quest_board.models(ctx, projects_by_name),
        "officer": officer_commands.model(ctx, ready_for_you, ask_models, party_models),
        "triage": triage_commands.model(ctx, triage.TRIAGE_DAYS),
        "dungeons": dungeon_models["dungeons"],
        "dungeon_suggestions": dungeon_models["suggestions"],
        "realm": _realm_model(),
        "guild_name": config.load_global(paths.global_config_path()).get("name"),
        "version": version.describe(version.REPO_ROOT),
    }
