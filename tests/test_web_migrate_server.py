import json
import threading
from unittest import mock

from guild import migrate_repos
from tests.migrate_case import AGENT, TwoHomesCase
from tests.web_migrate_case import WebMigrateMixin


class WebMigrateServerTests(WebMigrateMixin, TwoHomesCase):
    def setUp(self):
        super().setUp()
        self.prepare()
        self.serve()

    def _export_payload(self):
        return {"folder": str(self.package), "allow_live": False}

    def _status_with(self, changed):
        headers = {**self.headers(), **changed}
        headers = {name: value for name, value in headers.items() if value is not None}
        body = json.dumps(self._export_payload())
        return self.request("POST", "/api/migrate/export", headers, body)[0]

    def test_write_checks_match_the_other_endpoints(self):
        rejected = (
            ({"X-Guild-Token": None}, 403),
            ({"X-Guild-Token": "nope"}, 403),
            ({"Origin": "http://evil.example"}, 403),
            ({"Host": "evil.example"}, 421),
            ({"Content-Type": "text/plain"}, 415),
        )
        for changed, expected in rejected:
            with self.subTest(changed=changed):
                self.assertEqual(self._status_with(changed), expected)
        oversized = {"folder": "/" + "x" * 20000, "allow_live": False}
        self.assertEqual(self.post("export", oversized)[0], 413)
        self.assertEqual(self.server.migrations.snapshot(), {"export": None, "import": None})

    def test_bad_types_are_400(self):
        folder = str(self.package)
        applied = {"folder": folder, "renames": [], "confirm": "import", "plan": "x"}
        rejected = (
            ("export", {"folder": 3, "allow_live": False}),
            ("export", {"folder": folder, "allow_live": "yes"}),
            ("preview", {"folder": folder, "renames": "a=b"}),
            ("preview", {"folder": folder, "renames": [1]}),
            ("import", {**applied, "confirm": None}),
            ("import", {**applied, "plan": 1}),
        )
        for action, payload in rejected:
            with self.subTest(action=action, payload=payload):
                self.assertEqual(self.post(action, payload)[0], 400)

    def test_a_relative_or_broken_folder_is_refused(self):
        for folder in ("package", "./package", "", "~nobody-here/package", "/tmp/a\0b"):
            with self.subTest(folder=folder):
                status, body = self.post("preview", {"folder": folder, "renames": []})
                self.assertEqual(status, 422)
                self.assertIn("absolute path", body["error"])

    def test_the_home_sign_is_resolved_by_the_server(self):
        folder = "~/../usb/package"
        self.package = self.home / ".." / "usb" / "package"

        previewed = self.finish("preview", {"folder": folder, "renames": []})

        self.assertTrue(previewed["ok"], previewed["text"])
        self.assertEqual(previewed["folder"], folder)

    def test_wrong_typed_word_and_stale_plan_write_nothing(self):
        previewed = self.preview([])
        events = self.event_count()

        wrong = self.apply([], "yes", previewed["plan"])
        self.assertFalse(wrong["ok"])
        self.assertIn("not confirmed", wrong["text"])

        self.cli("idea", "add", "meanwhile", "--description", "new", "--project", "acme")
        stale = self.apply([], "import", previewed["plan"])
        self.assertFalse(stale["ok"])
        self.assertIn("changed since the preview", stale["text"])

        self.assertEqual(self.event_count(), events + 1)
        self.assertEqual(self.copies(), [])

    def test_an_unexpected_failure_shows_no_detail(self):
        with mock.patch("guild.commands.web_actions.migrate_import_commands.run", side_effect=RuntimeError("secret")):
            failed = self.preview([])

        self.assertEqual((failed["ok"], failed["text"]), (False, "internal error"))

    def test_a_long_export_leaves_the_board_serving_and_refuses_a_second_job(self):
        packing = threading.Event()
        release = threading.Event()
        pack = migrate_repos.pack_repo

        def slow(repo, target):
            packing.set()
            release.wait(10)
            return pack(repo, target)

        with mock.patch("guild.migrate_repos.pack_repo", slow):
            self.addCleanup(release.set)
            self.assertEqual(self.post("export", self._export_payload())[0], 200)
            self.assertTrue(packing.wait(5))

            self.assertTrue(self.board()["migration"]["export"]["running"])
            for action, payload in (
                ("export", self._export_payload()),
                ("preview", {"folder": str(self.package), "renames": []}),
            ):
                status, body = self.post(action, payload)
                self.assertEqual(status, 422)
                self.assertIn("is running", body["error"])
            for argv in (
                ["migrate", "export", str(self.package)],
                ["migrate", "import", str(self.package), "--dry-run"],
            ):
                code, out, err = self.run_cli(argv, AGENT, self.repo)
                self.assertEqual(code, 1)
                self.assertIn("is running", out + err)

            release.set()
            self.wait_until_idle()

        job = self.board()["migration"]["export"]
        self.assertTrue(job["ok"], job["text"])
