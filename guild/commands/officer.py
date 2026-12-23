import re
from datetime import date

from guild import db, events, names, officer, pii
from guild.errors import GuildError

_SECTIONS = (
    ("act_now", "act now"),
    ("close", "close"),
    ("drop", "drop"),
    ("finish", "finish"),
    ("revive", "revive"),
    ("pendings", "pendings"),
)
_PARTY_REF_RE = re.compile(r"^party:([^/]+)/g([1-9][0-9]*)$")
_ADVENTURER_REF_RE = re.compile(r"^adventurer:[1-9][0-9]*$")


def model(ctx, ready_for_you, ask_models, party_models):
    return officer.build(
        ctx.now,
        ready_for_you,
        ask_models,
        party_models,
        officer.open_pr_counts(ctx.conn),
        officer.load_keeps(ctx.conn, ctx.now),
        officer.pending_rows(ctx.conn),
        officer.load_resolved(ctx.conn),
    )


def _record(ctx, project, kind, payload):
    with db.writing(ctx.conn):
        events.record(ctx.conn, ctx.now, ctx.origin, None, ctx.session_id, project, kind, "local", payload)


def _live_party_row(ctx, name):
    names.validate_name(name, "party name")
    row = ctx.conn.execute("SELECT project, state FROM parties WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise GuildError("unknown party '{}'".format(name), 1)
    if row["state"] == "closed":
        raise GuildError("party '{}' is closed".format(name), 1)
    return row


def _valid_until(ctx, until):
    try:
        parsed = date.fromisoformat(until)
    except ValueError:
        raise GuildError("invalid --until '{}': use YYYY-MM-DD".format(until), 1) from None
    if parsed.isoformat() != until:
        raise GuildError("invalid --until '{}': use YYYY-MM-DD".format(until), 1)
    if until < officer.today(ctx.now):
        raise GuildError("--until '{}' is in the past".format(until), 1)
    return until


def keep(ctx, party, reason, until):
    row = _live_party_row(ctx, party)
    pii.validate_reason(reason, ctx.projects_dir, row["project"])
    valid_until = _valid_until(ctx, until)
    _record(ctx, row["project"], "officer.kept", {"party": party, "reason": reason.strip(), "until": valid_until})
    return "party '{}' kept until {}".format(party, valid_until)


def unkeep(ctx, party):
    names.validate_name(party, "party name")
    row = ctx.conn.execute("SELECT 1 FROM officer_keeps WHERE party = ?", (party,)).fetchone()
    if row is None:
        raise GuildError("party '{}' has no keep".format(party), 1)
    project = ctx.conn.execute("SELECT project FROM parties WHERE name = ?", (party,)).fetchone()
    _record(ctx, None if project is None else project["project"], "officer.unkept", {"party": party})
    return "party '{}' keep removed".format(party)


def _valid_ref(ref):
    party_match = _PARTY_REF_RE.match(ref)
    if party_match is not None:
        names.validate_name(party_match.group(1), "party name")
        return
    if _ADVENTURER_REF_RE.match(ref) is None:
        raise GuildError("invalid ref '{}': use party:<party>/g<generation> or adventurer:<id>".format(ref), 1)


def resolve(ctx, ref, reason):
    _valid_ref(ref)
    resolved_refs = {entry["ref"] for entry in officer.load_resolved(ctx.conn)}
    pending = next((row for row in officer.pending_rows(ctx.conn) if row["ref"] == ref), None)
    if pending is None or ref in resolved_refs:
        raise GuildError("no unresolved pending '{}'".format(ref), 1)
    pii.validate_reason(reason, ctx.projects_dir, pending["project"])
    _record(
        ctx,
        pending["project"],
        "officer.resolved",
        {"ref": ref, "text": pending["text"], "reason": reason.strip()},
    )
    return "pending '{}' resolved".format(ref)


def reopen(ctx, ref):
    _valid_ref(ref)
    row = ctx.conn.execute("SELECT 1 FROM officer_resolved WHERE ref = ?", (ref,)).fetchone()
    if row is None:
        raise GuildError("pending '{}' is not resolved".format(ref), 1)
    _record(ctx, None, "officer.reopened", {"ref": ref})
    return "pending '{}' reopened".format(ref)


def _section_lines(title, bucket):
    rows = bucket["rows"]
    label_width = max(len(row["label"]) for row in rows)
    reason_width = max(len(row["reason"]) for row in rows)
    lines = ["{} ({}):".format(title, len(rows) + bucket["more"])]
    lines.extend(
        "  {}  {}  {}".format(row["label"].ljust(label_width), row["reason"].ljust(reason_width), row["command"])
        for row in rows
    )
    if bucket["more"]:
        lines.append("  +{} more".format(bucket["more"]))
    return lines


def render(officer_model):
    sections = [(title, officer_model[key]) for key, title in _SECTIONS if officer_model[key]["rows"]]
    if not sections:
        return "officer: nothing to do"
    lines = ["officer:"]
    for title, bucket in sections:
        lines.extend(_section_lines(title, bucket))
    return "\n".join(lines)
