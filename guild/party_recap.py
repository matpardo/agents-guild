import json

from guild import merge_queue, notices, party_status, party_waits, raid_members, sanitize, timeutil

LINE_CAP = 8
NOTICE_TEXT_MAX = 80
_ACTIVITY_KINDS = (
    "session.working",
    "session.waiting",
    "session.stopped",
    "party.handed_off",
    "party.parked",
    "party.resumed",
)
_FINISHED_LIFECYCLES = ("merged", "closed")
_MAIN_KINDS = ("main.status_synced", "main.marked")
_BLOCKING_KINDS = ("ask-open", "blocked-external", "human-review", "human-merge", "checks-pending")


def since(conn, party_row):
    row = conn.execute(
        "SELECT MAX(ts) AS ts FROM events WHERE party = ? AND kind IN ({})".format(
            ", ".join("?" for _ in _ACTIVITY_KINDS)
        ),
        (party_row["name"], *_ACTIVITY_KINDS),
    ).fetchone()
    known = [moment for moment in (party_row["parked_at"], row["ts"]) if moment is not None]
    if known:
        return max(known)
    leader = conn.execute(
        "SELECT started_at FROM leaders WHERE party = ? AND generation = ?",
        (party_row["name"], party_row["generation"]),
    ).fetchone()
    if leader is None:
        return None
    return leader["started_at"]


def _short(text):
    single_line = sanitize.collapse_to_single_line(sanitize.strip_control_sequences(text))
    return single_line[:NOTICE_TEXT_MAX]


def _pr_changes(conn, party_name, since_ts):
    rows = conn.execute(
        "SELECT repo, number, lifecycle, last_activity_at FROM prs"
        " WHERE party = ? AND lifecycle IN ('merged', 'closed', 'ready') AND last_activity_at > ?",
        (party_name, since_ts),
    ).fetchall()
    return [
        (
            row["last_activity_at"],
            "pr {}#{} {}".format(row["repo"], row["number"], row["lifecycle"]),
            row["lifecycle"] in _FINISHED_LIFECYCLES,
        )
        for row in rows
    ]


def _ask_change(conn, party_name, event, payload):
    ask = conn.execute("SELECT party FROM asks WHERE id = ?", (payload["id"],)).fetchone()
    if ask is None or ask["party"] != party_name:
        return None
    return "ask #{} {}".format(payload["id"], event["kind"].split(".")[1]), True


def _notice_change(ctx, party_row, payload, raids):
    if payload["party"] == party_row["name"]:
        return None
    if not notices.targeting([payload], party_row["project"], True, raids):
        return None
    return "notice #{} {}: {}".format(payload["id"], payload["scope"], _short(payload["text"])), False


def _main_change(event, payload, last_red):
    repo = payload["repo"]
    red = bool(payload["red"])
    previous = last_red.get(repo)
    last_red[repo] = red
    if previous == red or (previous is None and not red):
        return None
    if red:
        return "main of {} red: {}".format(repo, _short(payload["reason"])), False
    return "main of {} green".format(repo), False


def changes(ctx, party_row, since_ts):
    name = party_row["name"]
    found = _pr_changes(ctx.conn, name, since_ts)
    raids = raid_members.member_raid_names(ctx.conn, ctx.now, name)
    rows = ctx.conn.execute(
        "SELECT kind, ts, payload FROM events WHERE (ts > ? AND kind IN ('ask.answered', 'ask.dismissed',"
        " 'notice.created')) OR (kind IN ('main.status_synced', 'main.marked') AND project = ?) ORDER BY seq ASC",
        (since_ts, party_row["project"]),
    ).fetchall()
    last_red = {}
    for event in rows:
        payload = json.loads(event["payload"])
        if event["kind"] in _MAIN_KINDS:
            change = _main_change(event, payload, last_red)
        elif event["kind"] == "notice.created":
            change = _notice_change(ctx, party_row, payload, raids)
        else:
            change = _ask_change(ctx.conn, name, event, payload)
        if change is not None and event["ts"] > since_ts:
            found.append((event["ts"], *change))
    return sorted(found)


def resume_cost_parts(pr_row):
    if pr_row["lifecycle"] in _FINISHED_LIFECYCLES:
        return []
    parts = merge_queue.review_reasons(
        pr_row["mergeable"], pr_row["review_decision"], pr_row["unresolved_threads"], pr_row["merge_state"]
    )
    if pr_row["checks_failing"] and not pr_row["checks_billing"]:
        parts.append("checks failing ({})".format(pr_row["checks_failing"]))
    return parts


def _blocked(ctx, party_row):
    return any(wait["kind"] in _BLOCKING_KINDS for wait in party_waits.for_party(ctx, party_row))


def build(ctx, party_row):
    if party_row["state"] == "closed" or party_status.has_live_leader(ctx, party_row):
        return None
    since_ts = since(ctx.conn, party_row)
    if since_ts is None:
        return None
    found = changes(ctx, party_row, since_ts)
    resolved = party_row["parked"] is None and any(resolves for moment, line, resolves in found)
    return {
        "since": since_ts,
        "since_label": "{} ago".format(timeutil.age_label(ctx.now, since_ts)),
        "lines": [line for moment, line, resolves in found[-LINE_CAP:]],
        "more": max(0, len(found) - LINE_CAP),
        "ready_to_resume": resolved and not _blocked(ctx, party_row),
    }
