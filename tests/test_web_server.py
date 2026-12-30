import contextlib
import http.client
import io
import json
import os
import shutil
import stat
import tempfile
import threading
from pathlib import Path
from unittest import mock

from guild import paths, webserver
from tests.testutil import GuildTestCase


class WebServerTestCase(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.state_dir)
        self.server = webserver.start(0, self.state_dir)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()
        super().tearDown()

    def _connection(self):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)

    def _get(self, path, host):
        return self._get_with_headers(path, {"Host": host, "X-Guild-Token": self.server.session_token})

    def _get_with_headers(self, path, headers):
        conn = self._connection()
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response, body


class RouteTests(WebServerTestCase):
    def _host(self):
        return "127.0.0.1:{}".format(self.port)

    def test_session_endpoint_is_gone(self):
        response, body = self._get("/api/session", self._host())
        self.assertEqual(response.status, 404)
        self.assertNotIn(self.server.session_token.encode("utf-8"), body)

    def test_api_get_without_token_is_forbidden(self):
        for path in ("/api/board", "/api/history", "/api/resources", "/api/asks/1", "/api/asks/answered"):
            with self.subTest(path=path):
                response, body = self._get_with_headers(path, {"Host": self._host()})
                self.assertEqual(response.status, 403)

    def test_api_get_with_wrong_token_is_forbidden(self):
        response, body = self._get_with_headers("/api/board", {"Host": self._host(), "X-Guild-Token": "nope"})
        self.assertEqual(response.status, 403)

    def test_api_get_with_token_is_served(self):
        response, body = self._get("/api/board", self._host())
        self.assertEqual(response.status, 200)

    def test_pages_and_static_files_need_no_token(self):
        for path in ("/", "/history", "/progress", "/app.js", "/app.css"):
            with self.subTest(path=path):
                response, body = self._get_with_headers(path, {"Host": self._host()})
                self.assertEqual(response.status, 200)

    def test_root_serves_index_html(self):
        response, body = self._get("/", self._host())
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
        self.assertIn(b"<!DOCTYPE html>", body)

    def test_app_js_served_as_javascript(self):
        response, body = self._get("/app.js", self._host())
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "application/javascript; charset=utf-8")
        self.assertTrue(body)

    def test_every_js_module_is_served_as_javascript(self):
        names = sorted(path.name for path in (webserver._WEB_DIR / "js").glob("*.js"))
        self.assertTrue(names)
        for name in names:
            with self.subTest(name=name):
                response, body = self._get("/js/" + name, self._host())
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Content-Type"), "application/javascript; charset=utf-8")
                self.assertEqual(body, (webserver._WEB_DIR / "js" / name).read_bytes())

    def test_app_css_served_as_css(self):
        response, body = self._get("/app.css", self._host())
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "text/css; charset=utf-8")
        self.assertTrue(body)

    def test_favicon_served_as_svg(self):
        response, body = self._get("/favicon.svg", self._host())
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "image/svg+xml")
        self.assertIn(b"<svg", body)

    def test_unknown_path_is_404(self):
        response, body = self._get("/nope", self._host())
        self.assertEqual(response.status, 404)

    def test_localhost_host_header_is_also_accepted(self):
        response, body = self._get("/", "localhost:{}".format(self.port))
        self.assertEqual(response.status, 200)

    def test_wrong_host_header_is_rejected(self):
        response, body = self._get("/", "evil.example")
        self.assertIn(response.status, (421, 403))

    def test_missing_host_header_is_rejected(self):
        conn = self._connection()
        conn.putrequest("GET", "/", skip_host=True)
        conn.endheaders()
        response = conn.getresponse()
        response.read()
        conn.close()
        self.assertIn(response.status, (421, 403))

    def test_post_is_405(self):
        conn = self._connection()
        conn.request("POST", "/api/board", headers={"Host": self._host()})
        response = conn.getresponse()
        response.read()
        conn.close()
        self.assertEqual(response.status, 405)

    def test_put_patch_delete_and_head_are_405(self):
        for method in ("PUT", "PATCH", "DELETE", "HEAD"):
            with self.subTest(method=method):
                conn = self._connection()
                conn.request(method, "/", headers={"Host": self._host()})
                response = conn.getresponse()
                response.read()
                conn.close()
                self.assertEqual(response.status, 405)

    def test_malformed_request_line_is_logged_as_a_server_error(self):
        import socket

        stderr_capture = io.StringIO()
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        with contextlib.redirect_stderr(stderr_capture):
            sock.sendall(b"not a valid http request line at all\r\n\r\n")
            response = sock.recv(4096)
        sock.close()
        self.assertIn(b"400", response)
        self.assertIn("guild web:", stderr_capture.getvalue())


class SecurityHeaderTests(WebServerTestCase):
    def _assert_security_headers(self, response):
        self.assertEqual(
            response.getheader("Content-Security-Policy"),
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")

    def test_security_headers_on_index(self):
        response, body = self._get("/", "127.0.0.1:{}".format(self.port))
        self._assert_security_headers(response)

    def test_security_headers_on_api(self):
        response, body = self._get("/api/board", "127.0.0.1:{}".format(self.port))
        self._assert_security_headers(response)

    def test_no_store_only_on_api(self):
        api_response, _ = self._get("/api/board", "127.0.0.1:{}".format(self.port))
        self.assertEqual(api_response.getheader("Cache-Control"), "no-store")
        index_response, _ = self._get("/", "127.0.0.1:{}".format(self.port))
        self.assertIsNone(index_response.getheader("Cache-Control"))


class BoardEndpointTests(WebServerTestCase):
    def test_board_json_shape(self):
        repo_dir = self.register_project("acme", ["acme/app"])
        self.run_cli(
            ["party", "start", "alpha", "--reason", "test reason", "--goal", "test goal", "--done-when", "test done"],
            "sess-1",
            repo_dir,
        )
        self.write_session(os.getpid(), "sess-1", "alpha-g1")

        response, body = self._get("/api/board", "127.0.0.1:{}".format(self.port))
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "application/json; charset=utf-8")
        payload = json.loads(body)
        self.assertEqual(
            set(payload),
            {
                "generated_at",
                "migration",
                "asks",
                "notices",
                "ideas",
                "exported_ideas",
                "adventurers",
                "health_jobs",
                "solo_players",
                "solo_channel",
                "solo_pending",
                "memory",
                "new_notice_count",
                "parties",
                "drift",
                "guild_activity",
                "raids",
                "merge_queues",
                "ready_for_you",
                "ready_for_review",
                "blocked",
                "projects",
                "bases",
                "project_names",
                "quest_boards",
                "officer",
                "triage",
                "dungeons",
                "dungeon_suggestions",
                "realm",
                "guild_name",
                "version",
            },
        )
        self.assertEqual([party["name"] for party in payload["parties"]], ["alpha"])
        self.assertEqual(payload["parties"][0]["status"]["name"], "unknown")
        self.assertEqual(payload["blocked"], [])


class _HungUpClient:
    def write(self, data):
        raise BrokenPipeError(32, "Broken pipe")


class ClientHangUpTests(GuildTestCase):
    def test_a_client_that_hung_up_is_not_an_error(self):
        handler = webserver.BoardRequestHandler.__new__(webserver.BoardRequestHandler)
        handler.request_version = "HTTP/1.1"
        handler.requestline = "GET /api/board HTTP/1.1"
        handler.command = "GET"
        handler.client_address = ("127.0.0.1", 0)
        handler.wfile = _HungUpClient()
        handler._write(200, b"{}", "application/json", "no-store")


class ServeForeverTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.state_dir)

    def test_prints_url_and_returns_0_on_keyboard_interrupt(self):
        stdout = io.StringIO()
        with mock.patch("http.server.ThreadingHTTPServer.serve_forever", side_effect=KeyboardInterrupt):
            with contextlib.redirect_stdout(stdout):
                exit_code = webserver.serve_forever(0, self.state_dir)
        self.assertEqual(exit_code, 0)
        self.assertRegex(stdout.getvalue(), r"guild web: http://127\.0\.0\.1:\d+/#t=[A-Za-z0-9_-]{40,}\n")

    def test_waits_for_the_due_jobs_ticker_before_returning(self):
        finished = threading.Event()

        def slow_ticker(stop_event, interval_seconds, state_dir, cwd, spawner):
            stop_event.wait()
            threading.Event().wait(0.3)
            finished.set()

        with mock.patch("guild.webserver.due_jobs.tick_until_stopped", side_effect=slow_ticker):
            with mock.patch("http.server.ThreadingHTTPServer.serve_forever", side_effect=KeyboardInterrupt):
                with contextlib.redirect_stdout(io.StringIO()):
                    webserver.serve_forever(0, self.state_dir)
        self.assertTrue(finished.is_set())


class SessionTokenPersistenceTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        self.state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.state_dir)
        self.token_path = self.state_dir / "web-token"

    def _start_token(self):
        server = webserver.start(0, self.state_dir)
        self.addCleanup(server.server_close)
        return server.session_token

    def test_two_starts_share_the_token(self):
        self.assertEqual(self._start_token(), self._start_token())

    def test_token_from_first_start_is_accepted_by_second_server(self):
        first = self._start_token()
        second = webserver.start(0, self.state_dir)
        thread = threading.Thread(target=second.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(second.server_close)
        self.addCleanup(second.shutdown)
        port = second.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/board", headers={"Host": "127.0.0.1:{}".format(port), "X-Guild-Token": first})
        status = conn.getresponse().status
        conn.close()
        self.assertEqual(status, 200)

    def test_token_file_is_private(self):
        self._start_token()
        self.assertEqual(stat.S_IMODE(self.token_path.stat().st_mode), 0o600)

    def test_broad_permissions_are_tightened(self):
        token = self._start_token()
        self.token_path.chmod(0o644)
        self.assertEqual(self._start_token(), token)
        self.assertEqual(stat.S_IMODE(self.token_path.stat().st_mode), 0o600)

    def test_invalid_content_is_replaced(self):
        for content in ("", "short", "!" * 43, "a" * 44, "a" * 43 + "\n\n"):
            self.token_path.write_text(content)
            token = self._start_token()
            self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
            self.assertEqual(self.token_path.read_text().strip(), token)

    def test_trailing_newline_is_accepted(self):
        self.token_path.write_text("a" * 43 + "\n")
        self.assertEqual(self._start_token(), "a" * 43)

    def test_symlink_is_replaced_without_following_it(self):
        target = self.state_dir / "elsewhere"
        target.write_text("b" * 43)
        self.token_path.symlink_to(target)
        token = self._start_token()
        self.assertNotEqual(token, "b" * 43)
        self.assertFalse(self.token_path.is_symlink())
        self.assertEqual(target.read_text(), "b" * 43)
        self.assertEqual(self.token_path.read_text().strip(), token)

    def test_token_is_printed_only_in_the_url_fragment(self):
        stdout = io.StringIO()
        with mock.patch("http.server.ThreadingHTTPServer.serve_forever", side_effect=KeyboardInterrupt):
            with contextlib.redirect_stdout(stdout):
                webserver.serve_forever(0, self.state_dir)
        token = self.token_path.read_text().strip()
        self.assertEqual(stdout.getvalue().count(token), 1)
        self.assertIn("/#t=" + token, stdout.getvalue())


class CliWiringTests(GuildTestCase):
    def test_web_command_delegates_to_webserver(self):
        with mock.patch("guild.commands.web.webserver.serve_forever", return_value=0) as mocked:
            code, out, err = self.run_cli(["web", "--port", "0"], None, None)
        self.assertEqual(code, 0)
        mocked.assert_called_once_with(0, paths.state_dir())

    def test_port_defaults_to_8765(self):
        with mock.patch("guild.commands.web.webserver.serve_forever", return_value=0) as mocked:
            code, out, err = self.run_cli(["web"], None, None)
        self.assertEqual(code, 0)
        mocked.assert_called_once_with(8765, paths.state_dir())


if __name__ == "__main__":
    import unittest

    unittest.main()


class StaticSnapshotTests(GuildTestCase):
    def test_static_files_are_served_from_start_time_snapshot(self):
        web_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, web_dir)
        shutil.copytree(webserver._WEB_DIR, web_dir, dirs_exist_ok=True)
        original = (web_dir / "app.js").read_bytes()
        patcher = mock.patch.object(webserver, "_WEB_DIR", web_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        state_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, state_dir)
        server = webserver.start(0, state_dir)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (web_dir / "app.js").write_bytes(b"changed")
        port = server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/app.js", headers={"Host": "127.0.0.1:{}".format(port)})
        body = conn.getresponse().read()
        conn.close()
        self.assertEqual(body, original)
