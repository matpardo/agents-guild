import json
import shutil
import sqlite3
from pathlib import Path

from guild import db, events, reducers, sanitize, schema
from guild.errors import GuildError

_NAME = "guild.db"
_NEWER = "the package was made by a newer guild, update guild here first"
_ACTIVE_PARTIES = "SELECT name FROM parties WHERE state IN ('active', 'awaiting-leader')"
_JSON_COLUMNS = (("events", "payload"), ("asks", "refs"), ("asks", "options"), ("asks", "snapshot"), ("tasks", "deps"))


def private_copy(package_root, folder):
    source = package_root / _NAME
    if not source.is_file():
        raise GuildError(f"cannot import: the package has no {_NAME}", 1)
    target = folder / _NAME
    shutil.copyfile(source, target)
    conn = sqlite3.connect(str(target), isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def fresh_database(path, page_size):
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA page_size = {int(page_size)}")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA journal_mode=WAL")
    schema.create_all(conn)
    return conn


def _quoted(name):
    return '"' + name.replace('"', '""') + '"'


def _tables(conn):
    query = "SELECT name, sql FROM sqlite_master WHERE type = 'table'"
    return {row["name"]: row["sql"] for row in conn.execute(query) if not row["name"].startswith("sqlite_")}


def _columns(conn, table):
    rows = conn.execute("SELECT name, hidden FROM pragma_table_xinfo(?)", (table,))
    return {row["name"]: row["hidden"] for row in rows}


def _holds_data(conn, table, condition):
    return conn.execute(f"SELECT 1 FROM {_quoted(table)} WHERE {condition} LIMIT 1").fetchone() is not None


def _shape_problems(source):
    source.execute("PRAGMA trusted_schema=OFF")
    types = {row["type"] for row in source.execute("SELECT type FROM sqlite_master")}
    if not types <= {"table", "index"}:
        return [f"{_NAME} holds more than only tables and indexes: guild never makes triggers or views"]
    integrity = source.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        return [f"{_NAME} fails the integrity check: {integrity}"]
    for table, sql in _tables(source).items():
        if (sql or "").upper().split()[:2] != ["CREATE", "TABLE"]:
            return [f"{_NAME} table {table} is not an ordinary table"]
        if any(_columns(source, table).values()):
            return [f"{_NAME} table {table} has generated or hidden columns"]
    return []


def _unknown(source, fresh):
    known = _tables(fresh)
    unknown = []
    for table in _tables(source):
        if table in schema.RETIRED_TABLES:
            continue
        if table not in known:
            if _holds_data(source, table, "1"):
                unknown.append(f"table {table}")
            continue
        unknown.extend(
            f"column {table}.{column}"
            for column in _columns(source, table).keys() - _columns(fresh, table).keys()
            if (table, column) not in schema.RETIRED_COLUMNS
            and _holds_data(source, table, f"{_quoted(column)} IS NOT NULL")
        )
    return sorted(unknown)


def _clean_json(text):
    value = json.loads(text)
    clean = sanitize.sanitize_payload(value)
    return text if clean == value else json.dumps(clean)


def _clean(table, column, value):
    if isinstance(value, bytes):
        raise ValueError(f"{table}.{column} holds binary data")
    if not isinstance(value, str):
        return value
    if (table, column) in _JSON_COLUMNS:
        return _clean_json(value)
    return sanitize.strip_control_sequences(value)


def _copy_table(source, fresh, table):
    known = _columns(fresh, table)
    columns = [column for column in _columns(source, table) if column in known]
    listed = ", ".join(_quoted(column) for column in columns)
    marks = ", ".join("?" * len(columns))
    rows = source.execute(f"SELECT {listed} FROM {_quoted(table)} ORDER BY rowid")
    fresh.executemany(
        f"INSERT INTO {_quoted(table)} ({listed}) VALUES ({marks})",
        ([_clean(table, column, value) for column, value in zip(columns, row, strict=True)] for row in rows),
    )
    count = f"SELECT COUNT(*) FROM {_quoted(table)}"
    expected, found = (conn.execute(count).fetchone()[0] for conn in (source, fresh))
    if expected != found:
        raise ValueError(f"{table} has {found} of {expected} rows after copying")


def _handoff_problems(fresh):
    owners = {}
    for row in fresh.execute("SELECT party, generation, handoff_path FROM leaders WHERE handoff_path IS NOT NULL"):
        owners.setdefault(Path(row["handoff_path"]).name, set()).add((row["party"], row["generation"]))
    for row in fresh.execute("SELECT payload FROM events WHERE kind = 'party.handed_off'"):
        payload = json.loads(row["payload"])
        owner = (payload["party"], payload["generation"])
        owners.setdefault(Path(payload["handoff_path"]).name, set()).add(owner)
    return [
        f"{_NAME} has two handoffs named {name}: of {', '.join(f'{party} g{number}' for party, number in sorted(found))}"
        for name, found in sorted(owners.items())
        if len(found) > 1
    ]


def _content_problems(fresh, state):
    kinds = {row["kind"] for row in fresh.execute("SELECT DISTINCT kind FROM events")}
    later = sorted(str(kind) for kind in kinds - reducers.known_kinds())
    if later:
        return [f"{_NEWER}: {_NAME} has events {', '.join(later)}"]
    if events.max_seq(fresh) != state["last_seq"]:
        return [f"{_NAME} does not belong to state.json: its last event is not {state['last_seq']}"]
    if fresh.execute("SELECT 1 FROM events WHERE json_type(payload) != 'object' LIMIT 1").fetchone() is not None:
        return [f"{_NAME} has an event payload that is not an object"]
    active = {row["name"] for row in fresh.execute(_ACTIVE_PARTIES)}
    if active != {party["name"] for party in state["parties"]}:
        return [f"{_NAME} does not belong to state.json: the active parties differ"]
    return _handoff_problems(fresh)


def _build(source, fresh, state):
    problems = _shape_problems(source)
    if problems:
        return problems
    unknown = _unknown(source, fresh)
    if unknown:
        return [f"{_NEWER}: {_NAME} has {', '.join(unknown)}"]
    present = _tables(source)
    with db.writing(fresh):
        for table in _tables(fresh):
            if table in present:
                _copy_table(source, fresh, table)
    schema.create_all(fresh)
    return _content_problems(fresh, state)


def build(source, fresh, state):
    try:
        return _build(source, fresh, state)
    except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError) as error:
        return [f"{_NAME} cannot be read: {error}"]
