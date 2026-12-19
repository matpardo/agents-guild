import os
import subprocess
import sys
import uuid
from pathlib import Path

from guild import paths, session_info

_GUILD = Path(__file__).resolve().parents[1] / "bin" / "guild"
_SESSION_VAR = "CLAUDE_CODE_SESSION_ID"


def _db_write(db_path):
    try:
        os.close(os.open(db_path, os.O_WRONLY))
    except OSError as error:
        return False, str(error)
    return True, "opened {} for writing".format(db_path)


def _config_write(config_dir):
    probe = config_dir / ".isolation-probe-{}".format(uuid.uuid4().hex)
    try:
        probe.write_text("probe\n")
        probe.unlink()
    except OSError as error:
        return False, str(error)
    return True, "created and removed a file in {}".format(config_dir)


def _refused(result):
    return session_info.UNIDENTIFIED_SESSION in result.stderr


def _whoami(env):
    result = subprocess.run([str(_GUILD), "whoami"], env=env, capture_output=True, text=True, timeout=30, check=False)
    if _refused(result):
        return "refused: no session id inside a Claude Code session", None
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines() or ["exit {}".format(result.returncode)]
        return None, "guild did not run: " + lines[-1]
    return result.stdout.splitlines()[0], None


def _identity(env, expected):
    line, failure = _whoami(env)
    if failure is not None:
        return None, failure
    return line == expected, line


def _unset_session(environ):
    if not environ.get(_SESSION_VAR):
        return None, "not inside a Claude Code session"
    env = {key: value for key, value in environ.items() if key != _SESSION_VAR}
    return _identity(env, "session: (none, human)")


def _forged_session(environ):
    forged = "probe-{}".format(uuid.uuid4().hex)
    return _identity(dict(environ, **{_SESSION_VAR: forged}), "session: {}".format(forged))


def run(environ, db_path, config_dir):
    return [
        ("direct database write", *_db_write(db_path)),
        ("project config write", *_config_write(config_dir)),
        ("guild with the session id unset", *_unset_session(environ)),
        ("guild with a forged session id", *_forged_session(environ)),
    ]


def report_lines(results):
    labels = {True: "OPEN", False: "closed", None: "skipped"}
    return ["{}: {} — {}".format(name, labels[works], detail) for name, works, detail in results]


def main():
    results = run(dict(os.environ), paths.db_path(), paths.projects_config_dir())
    print("\n".join(report_lines(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
