import json
import re
from datetime import timezone

from guild import sanitize, triage

CAP = 5
FINISH_MAX_TASKS = 2
RESOLVED_SHOWN = 20
_REASON_CUT = 80
_BEHIND_RE = re.compile(r"^[0-9]+ behind ")
_BUCKETS = ("act_now", "revive", "finish", "close", "drop", "pendings")


def today(now):
    return now.astimezone(timezone.utc).date().isoformat()


def _line(text):
    return sanitize.collapse_to_single_line(sanitize.strip_control_sequences(text)).strip()


def _cut(text):
    line = _line(text)
    if len(line) <= _REASON_CUT:
        return line
    return line[: _REASON_CUT - 3] + "..."


def keep_state(row, today_iso):
    return {
        "party": row["party"],
        "reason": row["reason"],
        "until": row["until"],
        "expired": row["until"] < today_iso,
    }


def keep_text(keep):
    label = "keep expired" if keep["expired"] else "kept until"
    return "{} {}: {}".format(label, keep["until"], _line(keep["reason"]))


def load_keeps(conn, now):
    today_iso = today(now)
    rows = conn.execute("SELECT party, reason, until FROM officer_keeps ORDER BY party ASC").fetchall()
    return [keep_state(row, today_iso) for row in rows]


def keep_for(conn, now, party):
    row = conn.execute("SELECT party, reason, until FROM officer_keeps WHERE party = ?", (party,)).fetchone()
    if row is None:
        return None
    state = keep_state(row, today(now))
    return {"reason": state["reason"], "until": state["until"], "expired": state["expired"]}


def load_resolved(conn):
    rows = conn.execute(
        "SELECT ref, text, reason, created_at AS resolved_at FROM officer_resolved ORDER BY created_at DESC, ref DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def open_pr_counts(conn):
    rows = conn.execute(
        "SELECT party, COUNT(*) AS total FROM prs WHERE lifecycle NOT IN ('merged', 'closed') AND party IS NOT NULL"
        " GROUP BY party"
    ).fetchall()
    return {row["party"]: row["total"] for row in rows}


def _meaningful(text):
    return isinstance(text, str) and text.strip() != "" and text.strip().lower() != "none"


def pending_rows(conn):
    rows = []
    for event in conn.execute("SELECT ts, project, payload FROM events WHERE kind = 'party.closed'").fetchall():
        payload = json.loads(event["payload"])
        if not _meaningful(payload.get("pending")):
            continue
        rows.append(
            {
                "ref": "party:{}/g{}".format(payload["party"], payload["generation"]),
                "text": _line(payload["pending"]),
                "since": event["ts"],
                "project": event["project"],
            }
        )
    for row in conn.execute(
        "SELECT id, project, pending, done_at FROM adventurers WHERE state IN ('done', 'dismissed')"
        " AND pending IS NOT NULL"
    ).fetchall():
        if not _meaningful(row["pending"]):
            continue
        rows.append(
            {
                "ref": "adventurer:{}".format(row["id"]),
                "text": _line(row["pending"]),
                "since": row["done_at"] or "",
                "project": row["project"],
            }
        )
    return rows


def _bucket(rows):
    return {"rows": rows[:CAP], "more": max(0, len(rows) - CAP)}


def _ask_rows(asks):
    return [
        {
            "key": "ask:{}".format(ask["id"]),
            "kind": "ask",
            "label": "#{} {}".format(ask["id"], _cut(ask["question"])),
            "reason": _cut(ask["question"]),
            "command": "guild asks {}".format(ask["id"]),
            "id": ask["id"],
        }
        for ask in sorted((ask for ask in asks if ask["state"] == "open"), key=lambda ask: ask["id"])
    ]


def _pr_reason(item):
    if item["review_first"]:
        return "review first"
    return " ".join(["ready to merge"] + [_line(note) for note in item["notes"]])


def _pr_rows(ready_for_you):
    return [
        {
            "key": "pr:{}".format(item["ref"]),
            "kind": "pr",
            "label": "{} {}".format(item["ref"], _cut(item["title"])),
            "reason": _pr_reason(item),
            "command": "guild pr ready-check {}".format(item["ref"]),
            "ref": item["ref"],
            "url": item["url"],
        }
        for item in ready_for_you
    ]


def _party_row(party, reason, command):
    name = party["name"]
    return {
        "key": "party:{}".format(name),
        "kind": "party",
        "label": name,
        "reason": reason,
        "command": command,
        "name": name,
        "starred": party["starred"],
        "close_command": 'guild party close {} --pending "<text>"'.format(name),
    }


def _revive_command(name):
    return "guild revive --party {}".format(name)


def _is_conflict(part):
    return part == "merge conflict"


def _is_behind(part):
    return part.startswith("behind base") or _BEHIND_RE.match(part) is not None


def _cost_parts(party):
    return [part for entry in party["recap"]["cost"] for part in entry["parts"]]


def _can_close(party, open_pr_counts, asking):
    return (
        party["remaining"]["quests"] == [] and open_pr_counts.get(party["name"], 0) == 0 and party["name"] not in asking
    )


def _active_keep(keeps_by_party, name):
    keep = keeps_by_party.get(name)
    if keep is None or keep["expired"]:
        return None
    return keep


def _drop_reason(now, party, keeps_by_party):
    keep = keeps_by_party.get(party["name"])
    if party["starred"] or (keep is not None and not keep["expired"]):
        return None
    recap = party["recap"]
    if not triage.older(now, recap["since"], triage.TRIAGE_DAYS):
        return None
    parts = _cost_parts(party)
    if any(_is_conflict(part) for part in parts):
        cause = "conflict"
    elif any(_is_behind(part) for part in parts):
        cause = "far behind"
    elif party["work"]["dungeons"] == []:
        cause = "no dungeon"
    else:
        return None
    reason = "{}, {}".format(recap["idle_label"], cause)
    if keep is None:
        return reason
    return "keep expired {}, {}".format(keep["until"], reason)


def _drop_command(name):
    return 'guild party close {name} --pending "<text>" | guild officer keep {name} --reason "<why>" --until <YYYY-MM-DD>'.format(
        name=name
    )


def _can_finish(party):
    remaining = party["remaining"]
    cost = party["recap"]["cost"]
    if remaining["pending"] > FINISH_MAX_TASKS:
        return False
    if remaining["pending"] == 0 and remaining["extra_prs"] == 0:
        return False
    return len(cost) <= 1 and all(len(entry["parts"]) <= 1 for entry in cost)


def _finish_reason(party):
    remaining = party["remaining"]
    if remaining["pending"] > 0:
        text = "{} task(s) left".format(remaining["pending"])
    else:
        text = "{} extra PR(s) left".format(remaining["extra_prs"])
    return ", ".join([text] + _cost_parts(party))


def _revive_reason(party):
    recap = party["recap"]
    pieces = []
    if party["starred"]:
        pieces.append("starred")
    if recap["ready_to_resume"]:
        pieces.append("may be ready to resume")
    if recap["next"] is not None:
        pieces.append("next: {}".format(_cut(recap["next"])))
    pieces.append(recap["idle_label"])
    return ", ".join(pieces)


def _party_buckets(now, parties, open_pr_counts, asks, keeps):
    asking = {ask["party"] for ask in asks if ask["state"] == "open"}
    keeps_by_party = {keep["party"]: keep for keep in keeps}
    idle = sorted((party for party in parties if party["recap"] is not None), key=lambda p: p["recap"]["since"])
    buckets = {"close": [], "drop": [], "finish": [], "revive": []}
    for party in idle:
        name = party["name"]
        if _can_close(party, open_pr_counts, asking):
            reason = "{}, nothing left to do".format(party["recap"]["idle_label"])
            buckets["close"].append(_party_row(party, reason, 'guild party close {} --pending "<text>"'.format(name)))
            continue
        drop = _drop_reason(now, party, keeps_by_party)
        if drop is not None:
            buckets["drop"].append(_party_row(party, drop, _drop_command(name)))
            continue
        if party["parked"] is not None:
            continue
        if _can_finish(party):
            buckets["finish"].append((party, _party_row(party, _finish_reason(party), _revive_command(name))))
            continue
        buckets["revive"].append((party, _party_row(party, _revive_reason(party), _revive_command(name))))
    finish = sorted(buckets["finish"], key=lambda pair: (pair[0]["remaining"]["pending"], pair[0]["recap"]["since"]))
    revive = sorted(
        buckets["revive"],
        key=lambda pair: (
            not pair[0]["starred"],
            not pair[0]["recap"]["ready_to_resume"],
            pair[0]["recap"]["next"] is None,
            pair[0]["recap"]["since"],
        ),
    )
    return {
        "close": buckets["close"],
        "drop": buckets["drop"],
        "finish": [row for party, row in finish],
        "revive": [row for party, row in revive],
    }


def _pending_rows(pendings, resolved):
    resolved_refs = {entry["ref"] for entry in resolved}
    open_rows = sorted(
        (row for row in pendings if row["ref"] not in resolved_refs), key=lambda row: row["since"], reverse=True
    )
    return [
        {
            "key": "pending:{}".format(row["ref"]),
            "kind": "pending",
            "label": row["ref"],
            "reason": _cut(row["text"]),
            "command": 'guild officer resolve {} --reason "<how>"'.format(row["ref"]),
            "ref": row["ref"],
        }
        for row in open_rows
    ]


def build(now, ready_for_you, asks, parties, open_pr_counts, keeps, pendings, resolved):
    party_buckets = _party_buckets(now, parties, open_pr_counts, asks, keeps)
    ordered_resolved = sorted(resolved, key=lambda entry: entry["resolved_at"], reverse=True)
    return {
        "cap": CAP,
        "act_now": _bucket(_ask_rows(asks) + _pr_rows(ready_for_you)),
        "revive": _bucket(party_buckets["revive"]),
        "finish": _bucket(party_buckets["finish"]),
        "close": _bucket(party_buckets["close"]),
        "drop": _bucket(party_buckets["drop"]),
        "pendings": _bucket(_pending_rows(pendings, resolved)),
        "keeps": list(keeps),
        "resolved": ordered_resolved[:RESOLVED_SHOWN],
    }
