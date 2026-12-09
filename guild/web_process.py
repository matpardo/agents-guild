import json
import os
import socket
import subprocess
import time

from guild import due_jobs
from guild.realm import hubconfig

_RECORD_NAME = "web.json"
_LOG_NAME = "web.log"
_POLL_SECONDS = 0.1
_PROBE_TIMEOUT_SECONDS = 1


def url(port, token):
    return "http://127.0.0.1:{}/#t={}".format(port, token)


def record(state_dir, pid, port, server_url):
    payload = {"pid": pid, "port": port, "url": server_url}
    hubconfig.write_atomic(state_dir / _RECORD_NAME, (json.dumps(payload) + "\n").encode("utf-8"))


def forget(state_dir, pid):
    recorded = _read(state_dir)
    if recorded is not None and recorded["pid"] == pid:
        (state_dir / _RECORD_NAME).unlink(missing_ok=True)


def running(state_dir):
    recorded = _read(state_dir)
    if recorded is None:
        return None
    if _pid_alive(recorded["pid"]) and _port_open(recorded["port"]):
        return recorded
    (state_dir / _RECORD_NAME).unlink(missing_ok=True)
    return None


def spawn(state_dir, port):
    descriptor = os.open(str(state_dir / _LOG_NAME), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "ab") as log:
        subprocess.Popen(
            due_jobs.launcher_argv(("web", "--port", str(port))),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            env={key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"},
            start_new_session=True,
        )


def log_tail(state_dir, line_count):
    log_path = state_dir / _LOG_NAME
    if not log_path.is_file():
        return []
    return log_path.read_text(errors="replace").splitlines()[-line_count:]


def wait_until(condition, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(_POLL_SECONDS)
    return condition()


def _read(state_dir):
    try:
        recorded = json.loads((state_dir / _RECORD_NAME).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(recorded, dict):
        return None
    if not all(isinstance(recorded.get(key), int) for key in ("pid", "port")):
        return None
    if not isinstance(recorded.get("url"), str):
        return None
    if recorded["pid"] <= 0 or not 0 < recorded["port"] < 65536:
        return None
    return recorded


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=_PROBE_TIMEOUT_SECONDS):
            return True
    except OSError:
        return False
