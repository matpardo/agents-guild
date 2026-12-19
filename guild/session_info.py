import json
import os
from pathlib import Path

from guild.errors import GuildError

UNIDENTIFIED_SESSION = (
    "this runs inside a Claude Code session but CLAUDE_CODE_SESSION_ID is not set, so it cannot act as the human; "
    "run guild without changing that variable, or run it from your own terminal"
)
_CLAUDE_PROCESS_NAME = "claude"
_START_TIME_INDEX = 19
_PROC = Path("/proc")
_REPLACEABLE_NAME_SOURCES = ("derived", "auto", "hook")


def pid_alive(pid):
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (ProcessLookupError, OverflowError, OSError):
        return False
    return True


def _stat_start_ticks(stat):
    _, separator, tail = stat.rpartition(")")
    fields = tail.split()
    if not separator or len(fields) <= _START_TIME_INDEX:
        return None
    return fields[_START_TIME_INDEX]


def _same_process(pid, proc_start):
    if not isinstance(proc_start, str):
        return True
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return True
    ticks = _stat_start_ticks(stat)
    return ticks is None or ticks == proc_start


def current_session_id():
    return os.environ.get("CLAUDE_CODE_SESSION_ID")


def _parent_and_name(stat):
    head, separator, tail = stat.rpartition(")")
    fields = tail.split()
    if not separator or len(fields) < 2:
        return None
    return int(fields[1]), head.partition("(")[2]


def runs_under_claude_code(pid, session_pids):
    while pid > 0:
        try:
            entry = _parent_and_name((_PROC / str(pid) / "stat").read_text(errors="replace"))
        except OSError:
            return False
        if entry is None:
            return False
        pid, name = entry
        if name == _CLAUDE_PROCESS_NAME or pid in session_pids:
            return True
    return False


def refuse_unidentified_session(sessions_dir):
    if current_session_id() is not None:
        return
    if runs_under_claude_code(os.getpid(), set(live_session_pids(sessions_dir).values())):
        raise GuildError(UNIDENTIFIED_SESSION, 1)


def _session_entry(sessions_dir, session_id):
    if not sessions_dir.is_dir():
        return None
    for entry in sessions_dir.glob("*.json"):
        try:
            data = json.loads(entry.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("sessionId") == session_id:
            return data
    return None


def read_session_name(sessions_dir, session_id):
    entry = _session_entry(sessions_dir, session_id)
    if entry is None:
        return None
    return entry.get("name")


def needs_title(sessions_dir, session_id, title):
    entry = _session_entry(sessions_dir, session_id)
    if entry is None:
        return False
    return entry.get("nameSource") in _REPLACEABLE_NAME_SOURCES and entry.get("name") != title


def name_once_titled(sessions_dir, session_id, title):
    if needs_title(sessions_dir, session_id, title):
        return title
    return read_session_name(sessions_dir, session_id)


def running_session_ids(sessions_dir):
    if not sessions_dir.is_dir():
        return set()
    ids = set()
    for entry in sessions_dir.glob("*.json"):
        try:
            data = json.loads(entry.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        session_id = data.get("sessionId")
        if session_id is not None:
            ids.add(session_id)
    return ids


def live_session_pids(sessions_dir):
    if not sessions_dir.is_dir():
        return {}
    pids = {}
    for entry in sessions_dir.glob("*.json"):
        try:
            data = json.loads(entry.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        session_id = data.get("sessionId")
        if session_id is not None and pid_alive(data.get("pid")) and _same_process(data["pid"], data.get("procStart")):
            pids[session_id] = data["pid"]
    return pids


def live_session_ids(sessions_dir):
    return set(live_session_pids(sessions_dir))


def tmux_pane_of(pid):
    try:
        entries = (_PROC / str(pid) / "environ").read_bytes().split(b"\0")
    except OSError:
        return None
    for entry in entries:
        if entry.startswith(b"TMUX_PANE="):
            return entry[len(b"TMUX_PANE=") :].decode(errors="replace") or None
    return None


def resolve_session_id(sessions_dir, session_name):
    if not sessions_dir.is_dir():
        return None
    for entry in sessions_dir.glob("*.json"):
        try:
            data = json.loads(entry.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("name") == session_name:
            return data.get("sessionId")
    return None


def adventurer_stopped(row, live_ids):
    return row["state"] == "active" and row["session_id"] not in live_ids


def adventurer_revivable(row, live_ids):
    return adventurer_stopped(row, live_ids) and row["health_job"] is None
