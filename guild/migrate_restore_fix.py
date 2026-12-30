import json
from pathlib import Path

from guild import db, events, paths

_WINDOW_KINDS = ("leader.window_launched", "leader.window_recorded", "health_window.launched")
_DROPPED_EVENTS = "DELETE FROM events WHERE kind LIKE 'session.%' OR kind = 'resources.sampled' OR kind IN (?, ?, ?)"
_MACHINE_TABLES = (
    "leader_windows",
    "health_windows",
    "session_status",
    "cursors",
    "transcript_cursors",
    "resource_samples",
    "resource_machine",
)
_JSON_COLUMNS = (("events", "payload"), ("asks", "snapshot"))


def _here(path):
    return str(paths.handoffs_dir() / Path(path).name)


def _rehomed(value):
    if isinstance(value, list):
        return [_rehomed(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {
        key: _here(item) if key == "handoff_path" and isinstance(item, str) else _rehomed(item)
        for key, item in value.items()
    }


def _rehome_handoffs(conn):
    for table, column in _JSON_COLUMNS:
        query = f"SELECT rowid AS row, {column} AS text FROM {table} WHERE {column} IS NOT NULL"
        for row in conn.execute(query).fetchall():
            value = json.loads(row["text"])
            rehomed = _rehomed(value)
            if rehomed != value:
                conn.execute(f"UPDATE {table} SET {column} = ? WHERE rowid = ?", (json.dumps(rehomed), row["row"]))
    for row in conn.execute("SELECT rowid AS row, handoff_path AS path FROM leaders").fetchall():
        if row["path"] is not None:
            conn.execute("UPDATE leaders SET handoff_path = ? WHERE rowid = ?", (_here(row["path"]), row["row"]))


def _remove_machine_state(conn):
    conn.execute(_DROPPED_EVENTS, _WINDOW_KINDS)
    for table in _MACHINE_TABLES:
        conn.execute(f"DELETE FROM {table}")


def apply(plan, now, origin):
    conn = plan.conn

    def record(party, project, kind, visibility, payload):
        events.record(conn, now, origin, party, None, project, kind, visibility, payload)

    with db.writing(conn):
        _rehome_handoffs(conn)
        _remove_machine_state(conn)
        for party in plan.parties:
            name = party["name"]
            generation = conn.execute("SELECT generation FROM parties WHERE name = ?", (name,)).fetchone()[0]
            located = {"party": name, "generation": generation, "session_id": None}
            place = {"cwd": party["cwd"], "permission_mode": party["permission_mode"]}
            record(name, party["project"], "leader.located", "local", {**located, **place})
        for claim in plan.claims():
            released = {"project": claim["project"], "area": claim["area"]}
            record(claim["party"], claim["project"], "claim.released", "guild", released)
        for player in plan.players_to_pause():
            paused = {"repo": player["repo"], "job": player["job"]}
            record(None, player["project"], "solo.paused", "guild", paused)
