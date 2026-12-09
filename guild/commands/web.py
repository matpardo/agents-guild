import os
import signal

from guild import paths, web_process, webserver
from guild.errors import GuildError

_START_TIMEOUT_SECONDS = 5
_STOP_TIMEOUT_SECONDS = 5
_LOG_TAIL_LINES = 10


def run(action, port):
    state_dir = paths.state_dir()
    if action is None:
        return webserver.serve_forever(port, state_dir)
    if action == "start":
        return _start(state_dir, port)
    if action == "stop":
        return _stop(state_dir)
    if action == "restart":
        return _restart(state_dir, port)
    return _url(state_dir)


def _start(state_dir, port):
    live = web_process.running(state_dir)
    if live is not None:
        print("guild web: already running: {}".format(live["url"]))
        return 0
    paths.ensure_private_dir(state_dir)
    web_process.spawn(state_dir, port)
    if not web_process.wait_until(lambda: web_process.running(state_dir) is not None, _START_TIMEOUT_SECONDS):
        tail = "\n".join(web_process.log_tail(state_dir, _LOG_TAIL_LINES))
        raise GuildError("web: did not start within {}s\n{}".format(_START_TIMEOUT_SECONDS, tail).rstrip(), 1)
    print("guild web: {}".format(web_process.running(state_dir)["url"]))
    return 0


def _stop(state_dir):
    live = web_process.running(state_dir)
    if live is None:
        print("guild web: not running")
        return 0
    os.kill(live["pid"], signal.SIGTERM)
    if not web_process.wait_until(lambda: web_process.running(state_dir) is None, _STOP_TIMEOUT_SECONDS):
        os.kill(live["pid"], signal.SIGKILL)
        web_process.forget(state_dir, live["pid"])
    print("guild web: stopped (pid {})".format(live["pid"]))
    return 0


def _restart(state_dir, port):
    live = web_process.running(state_dir)
    restart_port = port if live is None else live["port"]
    _stop(state_dir)
    return _start(state_dir, restart_port)


def _url(state_dir):
    live = web_process.running(state_dir)
    if live is None:
        raise GuildError("web: not running", 1)
    print(live["url"])
    return 0
