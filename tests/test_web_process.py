import contextlib
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

from guild import due_jobs, paths, web_process, webserver
from tests.testutil import GuildTestCase

_IGNORES_SIGTERM = (
    "import signal, socket, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "listener = socket.socket()\n"
    "listener.bind(('127.0.0.1', 0))\n"
    "listener.listen()\n"
    "print(listener.getsockname()[1], flush=True)\n"
    "time.sleep(60)\n"
)


def _listener():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    return listener


def _closed_port():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()
    return port


def _dead_pid():
    child = subprocess.Popen(["true"])
    child.wait()
    return child.pid


class RunningTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.state_dir)
        self.record_path = self.state_dir / "web.json"

    def test_no_record_is_not_running(self):
        self.assertIsNone(web_process.running(self.state_dir))

    def test_malformed_records_are_not_running(self):
        for content in (
            "not json",
            "[]",
            '{"pid": 1}',
            '{"pid": 0, "port": 80, "url": "u"}',
            '{"pid": 1, "port": 0, "url": "u"}',
        ):
            with self.subTest(content=content):
                self.record_path.write_text(content)
                self.assertIsNone(web_process.running(self.state_dir))

    def test_live_pid_with_open_port_is_running(self):
        listener = _listener()
        self.addCleanup(listener.close)
        port = listener.getsockname()[1]
        web_process.record(self.state_dir, os.getpid(), port, "http://x")
        self.assertEqual(web_process.running(self.state_dir), {"pid": os.getpid(), "port": port, "url": "http://x"})

    def test_dead_pid_is_stale_and_removed(self):
        listener = _listener()
        self.addCleanup(listener.close)
        web_process.record(self.state_dir, _dead_pid(), listener.getsockname()[1], "http://x")
        self.assertIsNone(web_process.running(self.state_dir))
        self.assertFalse(self.record_path.exists())

    def test_closed_port_is_stale_and_removed(self):
        web_process.record(self.state_dir, os.getpid(), _closed_port(), "http://x")
        self.assertIsNone(web_process.running(self.state_dir))
        self.assertFalse(self.record_path.exists())

    def test_record_is_private(self):
        web_process.record(self.state_dir, os.getpid(), 1, "http://x")
        self.assertEqual(self.record_path.stat().st_mode & 0o777, 0o600)

    def test_forget_keeps_another_process_record(self):
        web_process.record(self.state_dir, os.getpid(), 1, "http://x")
        web_process.forget(self.state_dir, os.getpid() + 1)
        self.assertTrue(self.record_path.exists())
        web_process.forget(self.state_dir, os.getpid())
        self.assertFalse(self.record_path.exists())

    def test_log_tail_without_log_is_empty(self):
        self.assertEqual(web_process.log_tail(self.state_dir, 3), [])


class ServeForeverRecordTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.state_dir)

    def _serve(self, while_serving):
        stdout = io.StringIO()
        with mock.patch("http.server.ThreadingHTTPServer.serve_forever", side_effect=while_serving):
            with contextlib.redirect_stdout(stdout):
                exit_code = webserver.serve_forever(0, self.state_dir)
        return exit_code, stdout.getvalue()

    def test_records_itself_while_serving_and_forgets_on_exit(self):
        seen = []

        def while_serving():
            seen.append(json.loads((self.state_dir / "web.json").read_text()))
            raise KeyboardInterrupt

        exit_code, out = self._serve(while_serving)
        self.assertEqual(exit_code, 0)
        self.assertEqual(seen[0]["pid"], os.getpid())
        self.assertEqual(out, "guild web: {}\n".format(seen[0]["url"]))
        self.assertIn(":{}/#t=".format(seen[0]["port"]), seen[0]["url"])
        self.assertFalse((self.state_dir / "web.json").exists())

    def test_sigterm_stops_cleanly_and_restores_the_handler(self):
        before = signal.getsignal(signal.SIGTERM)

        def while_serving():
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(5)

        exit_code, _ = self._serve(while_serving)
        self.assertEqual(exit_code, 0)
        self.assertFalse((self.state_dir / "web.json").exists())
        self.assertIs(signal.getsignal(signal.SIGTERM), before)


class DetachedCliTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        due_dir = paths.ensure_private_dir(paths.state_dir() / "due")
        for name in due_jobs.JOBS:
            (due_dir / name).touch()
        self.addCleanup(self.run_cli, ["web", "stop"], None, None)

    def test_start_url_restart_stop(self):
        code, out, err = self.run_cli(["web", "start", "--port", "0"], None, None)
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"^guild web: http://127\.0\.0\.1:\d+/#t=[A-Za-z0-9_-]{43}\n$")
        started_url = out.removeprefix("guild web: ").strip()
        first_pid = web_process.running(paths.state_dir())["pid"]
        self.assertEqual((paths.state_dir() / "web.log").stat().st_mode & 0o777, 0o600)

        code, out, err = self.run_cli(["web", "url"], None, None)
        self.assertEqual((code, out), (0, started_url + "\n"))

        code, out, err = self.run_cli(["web", "start", "--port", "0"], None, None)
        self.assertEqual((code, out), (0, "guild web: already running: {}\n".format(started_url)))

        code, out, err = self.run_cli(["web", "restart"], None, None)
        self.assertEqual(code, 0, err)
        self.assertTrue(out.endswith("guild web: {}\n".format(started_url)), out)
        self.assertNotEqual(web_process.running(paths.state_dir())["pid"], first_pid)

        code, out, err = self.run_cli(["web", "stop"], None, None)
        self.assertEqual(code, 0, err)
        self.assertIn("stopped", out)
        self.assertIsNone(web_process.running(paths.state_dir()))

        code, out, err = self.run_cli(["web", "url"], None, None)
        self.assertEqual(code, 1)
        self.assertIn("not running", err)

    def test_stop_when_not_running_says_so(self):
        code, out, err = self.run_cli(["web", "stop"], None, None)
        self.assertEqual((code, out), (0, "guild web: not running\n"))

    def test_start_that_never_comes_up_fails_with_the_log_tail(self):
        state_dir = paths.state_dir()
        (state_dir / "web.log").write_text("boom: port in use\n")
        with mock.patch("guild.commands.web._START_TIMEOUT_SECONDS", 0.2):
            with mock.patch("guild.web_process.spawn") as spawn:
                code, out, err = self.run_cli(["web", "start", "--port", "1"], None, None)
        spawn.assert_called_once_with(state_dir, 1)
        self.assertEqual(code, 1)
        self.assertIn("did not start", err)
        self.assertIn("boom: port in use", err)

    def test_stop_kills_a_server_that_ignores_sigterm(self):
        child = subprocess.Popen([sys.executable, "-c", _IGNORES_SIGTERM], stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.wait)
        port = int(child.stdout.readline())
        child.stdout.close()
        web_process.record(paths.ensure_private_dir(paths.state_dir()), child.pid, port, "http://x")
        with mock.patch("guild.commands.web._STOP_TIMEOUT_SECONDS", 0.3):
            code, out, err = self.run_cli(["web", "stop"], None, None)
        self.assertEqual(code, 0, err)
        self.assertEqual(child.wait(timeout=5), -signal.SIGKILL)
        self.assertIsNone(web_process.running(paths.state_dir()))


if __name__ == "__main__":
    import unittest

    unittest.main()
