import os
from unittest import mock

from guild import db, isolation_probe, paths
from tests.testutil import GuildTestCase


class IsolationProbeTests(GuildTestCase):
    def setUp(self):
        super().setUp()
        db.connect(paths.db_path()).close()
        self.config = paths.projects_config_dir()
        self.config.mkdir(parents=True, exist_ok=True)

    def results(self, environ):
        rows = isolation_probe.run(environ, paths.db_path(), self.config)
        return {name: works for name, works, _ in rows}

    def test_every_bypass_is_open_for_the_same_user(self):
        environ = dict(os.environ, CLAUDE_CODE_SESSION_ID="sess-1")
        self.assertEqual(
            self.results(environ),
            {
                "direct database write": True,
                "project config write": True,
                "guild with the session id unset": True,
                "guild with a forged session id": True,
            },
        )
        self.assertEqual(list(self.config.iterdir()), [])

    def test_unset_probe_is_skipped_outside_a_session(self):
        environ = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}
        self.assertIsNone(self.results(environ)["guild with the session id unset"])

    def test_read_only_database_and_config_are_closed(self):
        os.chmod(paths.db_path(), 0o400)
        os.chmod(self.config, 0o500)
        try:
            results = self.results(dict(os.environ))
        finally:
            os.chmod(paths.db_path(), 0o600)
            os.chmod(self.config, 0o700)
        self.assertFalse(results["direct database write"])
        self.assertFalse(results["project config write"])

    def test_missing_database_is_closed_and_not_created(self):
        missing = self.root / "absent.db"
        works, _ = isolation_probe.run(dict(os.environ), missing, self.config)[0][1:]
        self.assertFalse(works)
        self.assertFalse(missing.exists())

    def test_guild_that_cannot_run_is_skipped_not_closed(self):
        environ = dict(os.environ, CLAUDE_CODE_SESSION_ID="sess-1")
        with mock.patch.object(isolation_probe, "_GUILD", "/bin/false"):
            rows = isolation_probe.run(environ, paths.db_path(), self.config)
        self.assertEqual([(works, detail) for _, works, detail in rows[2:]], [(None, "guild did not run: exit 1")] * 2)

    def test_report_names_each_result(self):
        lines = isolation_probe.report_lines([("a", True, "x"), ("b", False, "y"), ("c", None, "z")])
        self.assertEqual(lines, ["a: OPEN — x", "b: closed — y", "c: skipped — z"])
