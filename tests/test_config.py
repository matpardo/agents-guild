import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from guild import config
from guild.errors import GuildError

_BASE_CONFIG = {"name": "acme", "paths": ["/tmp/acme/*"], "github": {"repos": ["acme/app"]}}


class ValidateProjectConfigTests(unittest.TestCase):
    def test_accepts_minimal_valid_config(self):
        config.validate_project_config({"name": "acme", "paths": ["/tmp/acme/*"], "github": {"repos": ["acme/app"]}})

    def test_rejects_missing_name(self):
        with self.assertRaises(GuildError):
            config.validate_project_config({"paths": ["/tmp/*"], "github": {"repos": []}})

    def test_rejects_missing_paths(self):
        with self.assertRaises(GuildError):
            config.validate_project_config({"name": "acme", "github": {"repos": []}})

    def test_rejects_missing_github_repos(self):
        with self.assertRaises(GuildError):
            config.validate_project_config({"name": "acme", "paths": ["/tmp/*"]})

    def test_human_ready_accepts_ci_label(self):
        config.validate_project_config(dict(_BASE_CONFIG, human_ready={"ci_label": "run-ci"}))
        config.validate_project_config(dict(_BASE_CONFIG, human_ready={}))

    def test_human_ready_rejects_bad_shapes(self):
        for bad in ("run-ci", {"ci_label": ""}, {"ci_label": 3}, {"trace_validator": ["x"]}, {"other": 1}):
            with self.assertRaises(GuildError, msg=bad):
                config.validate_project_config(dict(_BASE_CONFIG, human_ready=bad))

    def test_human_ready_accepts_trace_validator(self):
        validator = {"command": ["check", "{head_sha}"], "timeout_seconds": 30}
        config.validate_project_config(dict(_BASE_CONFIG, human_ready={"trace_validator": validator}))
        config.validate_project_config(
            dict(_BASE_CONFIG, human_ready={"ci_label": "run-ci", "trace_validator": validator})
        )

    def test_human_ready_rejects_bad_trace_validator(self):
        good = {"command": ["check"], "timeout_seconds": 30}
        bad_validators = [
            ["x"],
            {"timeout_seconds": 30},
            {"command": ["check"]},
            dict(good, extra=1),
            dict(good, command=[]),
            dict(good, command="x"),
            dict(good, command=[""]),
            dict(good, command=[1]),
            dict(good, command=["check", "a\x00b"]),
            dict(good, timeout_seconds=0),
            dict(good, timeout_seconds=-1),
            dict(good, timeout_seconds=True),
            dict(good, timeout_seconds="30"),
            dict(good, timeout_seconds=301),
        ]
        for bad in bad_validators:
            with self.assertRaises(GuildError, msg=bad):
                config.validate_project_config(dict(_BASE_CONFIG, human_ready={"trace_validator": bad}))

    def test_human_ready_accepts_notice_comments(self):
        rules = [{"author": "notifier", "text": "Usage notice"}]
        config.validate_project_config(dict(_BASE_CONFIG, human_ready={"notice_comments": rules}))
        config.validate_project_config(dict(_BASE_CONFIG, human_ready={"notice_comments": []}))

    def test_human_ready_rejects_bad_notice_comments(self):
        good = {"author": "notifier", "text": "x"}
        bad_values = [
            "x",
            {"author": "a", "text": "b"},
            [["a", "b"]],
            [dict(good, extra=1)],
            [{"text": "x"}],
            [{"author": "a"}],
            [dict(good, author="")],
            [dict(good, text="")],
            [dict(good, text=3)],
            [{"author": "notifier", "pattern": "^x"}],
            [{"author": "notifier", "text": "x", "pattern": "^x"}],
            [dict(good, author=3)],
        ]
        for bad in bad_values:
            with self.assertRaises(GuildError, msg=bad):
                config.validate_project_config(dict(_BASE_CONFIG, human_ready={"notice_comments": bad}))

    def test_human_ready_rejects_bad_notice_comments_naming_the_key(self):
        rules = [{"author": "notifier", "pattern": "^x"}]
        with self.assertRaises(GuildError) as raised:
            config.validate_project_config(dict(_BASE_CONFIG, human_ready={"notice_comments": rules}))
        self.assertIn("human_ready.notice_comments", str(raised.exception))
        self.assertEqual(raised.exception.exit_code, 1)

    def test_allows_unknown_keys(self):
        config.validate_project_config(
            {
                "name": "acme",
                "paths": ["/tmp/*"],
                "github": {"repos": []},
                "jira": {"project": "DEMO"},
            }
        )

    def test_accepts_tracker_without_browse_url(self):
        config.validate_project_config(
            {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "tracker": {"kind": "jira-acli"}}
        )

    def test_accepts_tracker_browse_url_starting_with_https(self):
        config.validate_project_config(
            {
                "name": "acme",
                "paths": ["/tmp/*"],
                "github": {"repos": []},
                "tracker": {"kind": "jira-acli", "browse_url": "https://tracker.example/browse/"},
            }
        )

    def test_rejects_tracker_browse_url_without_https(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {
                    "name": "acme",
                    "paths": ["/tmp/*"],
                    "github": {"repos": []},
                    "tracker": {"kind": "jira-acli", "browse_url": "http://tracker.example/browse/"},
                }
            )

    def test_rejects_tracker_without_kind(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "tracker": {}}
            )

    def test_rejects_unknown_tracker_kind_listing_the_valid_ones(self):
        with self.assertRaises(GuildError) as raised:
            config.validate_project_config(
                {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "tracker": {"kind": "jira"}}
            )
        self.assertIn("jira-acli", str(raised.exception))

    def _with_next(self, next_config):
        return {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "next": next_config}

    def test_accepts_next_without_stale_hours(self):
        config.validate_project_config(self._with_next({}))

    def test_accepts_positive_integer_stale_hours(self):
        config.validate_project_config(self._with_next({"stale_hours": 8}))

    def test_rejects_invalid_stale_hours(self):
        for value in (0, -1, "8", True, 1.5, None):
            with self.subTest(value=value):
                with self.assertRaises(GuildError):
                    config.validate_project_config(self._with_next({"stale_hours": value}))

    def test_rejects_next_that_is_not_an_object(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_next("8"))

    def _with_notify(self, notify):
        return {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "notify": notify}

    def test_accepts_notify_command_list(self):
        config.validate_project_config(self._with_notify({"command": ["notify-send", "guild"]}))

    def test_rejects_notify_that_is_not_an_object(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_notify(["notify-send"]))

    def test_rejects_notify_without_command(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_notify({}))

    def test_rejects_notify_with_extra_keys(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_notify({"command": ["x"], "shell": True}))

    def test_rejects_notify_command_string(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_notify({"command": "notify-send guild"}))

    def test_rejects_empty_notify_command(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(self._with_notify({"command": []}))

    def test_rejects_notify_command_with_empty_or_non_string_item(self):
        for command in (["notify-send", ""], ["notify-send", 3]):
            with self.subTest(command=command):
                with self.assertRaises(GuildError):
                    config.validate_project_config(self._with_notify({"command": command}))

    def _with_lifecycle(self, lifecycle):
        return {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "lifecycle": lifecycle}

    def _assert_lifecycle_rejected(self, lifecycle, fragment):
        with self.assertRaises(GuildError) as raised:
            config.validate_project_config(self._with_lifecycle(lifecycle))
        self.assertIn(fragment, raised.exception.message)

    def test_accepts_absent_lifecycle(self):
        config.validate_project_config({"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}})

    def test_accepts_valid_lifecycle(self):
        config.validate_project_config(
            self._with_lifecycle(
                {
                    "on_pr_merged": {"command": ["scripts/cleanup-merged.sh", "--dry-run"], "timeout_minutes": 30},
                    "on_pr_closed": {"command": ["scripts/cleanup-merged.sh"], "timeout_minutes": 5},
                }
            )
        )

    def test_accepts_lifecycle_ok_exit_codes(self):
        config.validate_project_config(
            self._with_lifecycle({"on_pr_merged": {"command": ["x"], "timeout_minutes": 1, "ok_exit_codes": [5, 255]}})
        )

    def test_rejects_invalid_lifecycle_ok_exit_codes(self):
        for codes in (5, "5", [], [0], [256], [-1], [True], [1.5], ["5"], [5, 5]):
            with self.subTest(codes=codes):
                self._assert_lifecycle_rejected(
                    {"on_pr_merged": {"command": ["x"], "timeout_minutes": 1, "ok_exit_codes": codes}},
                    "project config 'lifecycle.on_pr_merged.ok_exit_codes' must be a non-empty list of unique integers",
                )

    def test_rejects_lifecycle_that_is_not_an_object(self):
        self._assert_lifecycle_rejected(["x"], "'lifecycle' must be an object")

    def test_rejects_unknown_lifecycle_event(self):
        self._assert_lifecycle_rejected({"on_main_red": {"command": ["x"], "timeout_minutes": 1}}, "on_main_red")

    def test_rejects_lifecycle_command_string(self):
        self._assert_lifecycle_rejected(
            {"on_pr_merged": {"command": "scripts/x.sh", "timeout_minutes": 1}},
            "project config 'lifecycle.on_pr_merged.command' must be a non-empty list of strings",
        )

    def test_rejects_bare_list_event_value_with_hint(self):
        self._assert_lifecycle_rejected(
            {"on_pr_merged": ["scripts/x.sh"]},
            "project config 'lifecycle.on_pr_merged' must be an object with 'command' and 'timeout_minutes'",
        )

    def test_rejects_empty_lifecycle_command(self):
        self._assert_lifecycle_rejected(
            {"on_pr_merged": {"command": [], "timeout_minutes": 1}}, "'lifecycle.on_pr_merged.command'"
        )

    def test_rejects_lifecycle_command_with_empty_element(self):
        self._assert_lifecycle_rejected(
            {"on_pr_merged": {"command": ["x", ""], "timeout_minutes": 1}}, "'lifecycle.on_pr_merged.command'"
        )

    def test_rejects_missing_timeout(self):
        self._assert_lifecycle_rejected(
            {"on_pr_closed": {"command": ["x"]}}, "exactly the keys 'command' and 'timeout_minutes'"
        )

    def test_rejects_invalid_timeout_values(self):
        for timeout in (True, 0, -3, "30", 1.5):
            with self.subTest(timeout=timeout):
                self._assert_lifecycle_rejected(
                    {"on_pr_merged": {"command": ["x"], "timeout_minutes": timeout}},
                    "project config 'lifecycle.on_pr_merged.timeout_minutes' must be a positive integer",
                )

    def test_rejects_timeout_above_one_day(self):
        self._assert_lifecycle_rejected({"on_pr_merged": {"command": ["x"], "timeout_minutes": 1441}}, "at most 1440")

    def test_accepts_timeout_of_one_day(self):
        config.validate_project_config(
            self._with_lifecycle({"on_pr_merged": {"command": ["x"], "timeout_minutes": 1440}})
        )

    def test_rejects_project_names_that_traverse_paths(self):
        for name in ("../evil", "a/b", ".hidden", "a..b"):
            with self.subTest(name=name):
                with self.assertRaises(GuildError):
                    config.validate_project_config({"name": name, "paths": ["/tmp/*"], "github": {"repos": []}})

    def test_rejects_extra_lifecycle_event_key(self):
        self._assert_lifecycle_rejected(
            {"on_pr_merged": {"command": ["x"], "timeout_minutes": 1, "shell": True}},
            "exactly the keys 'command' and 'timeout_minutes'",
        )

    def test_rejects_tracker_that_is_not_an_object(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "tracker": "jira"}
            )

    def test_accepts_shared_areas_with_ttl(self):
        config.validate_project_config(
            {
                "name": "acme",
                "paths": ["/tmp/*"],
                "github": {"repos": []},
                "shared_areas": ["config/routes.rb", "db/migrate/*"],
                "shared_area_claim_ttl": "2h",
            }
        )

    def test_rejects_shared_areas_without_ttl(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {
                    "name": "acme",
                    "paths": ["/tmp/*"],
                    "github": {"repos": []},
                    "shared_areas": ["config/routes.rb"],
                }
            )

    def test_rejects_shared_areas_that_is_not_a_list_of_strings(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {
                    "name": "acme",
                    "paths": ["/tmp/*"],
                    "github": {"repos": []},
                    "shared_areas": [1, 2],
                    "shared_area_claim_ttl": "2h",
                }
            )

    def test_accepts_migration_paths(self):
        config.validate_project_config(
            {
                "name": "acme",
                "paths": ["/tmp/*"],
                "github": {"repos": []},
                "migration_paths": ["db/migrate/*.rb"],
            }
        )

    def test_rejects_migration_paths_that_is_not_a_list_of_strings(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {
                    "name": "acme",
                    "paths": ["/tmp/*"],
                    "github": {"repos": []},
                    "migration_paths": "db/migrate/*",
                }
            )

    def test_accepts_state_paths(self):
        config.validate_project_config(
            {
                "name": "acme",
                "paths": ["/tmp/*"],
                "github": {"repos": []},
                "state_paths": ["~/.local/share/tool/queue", "/var/tmp/tool.db"],
            }
        )

    def test_rejects_bad_state_paths(self):
        home = str(Path.home())
        bad = (
            "~/queue",
            [1],
            [""],
            ["queue"],
            ["~other/queue"],
            ["~/queue/*"],
            ["~/queue-?"],
            ["~/[q]"],
            ["~/a\x00b"],
            ["/"],
            ["//"],
            ["~/"],
            ["~/queue/.."],
            [home],
            ["~/queue", "~/queue"],
            ["~/queue", home + "/queue/"],
        )
        for value in bad:
            with self.subTest(value=value), self.assertRaises(GuildError):
                config.validate_project_config(
                    {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "state_paths": value}
                )

    def test_rejects_shared_area_claim_ttl_with_bad_format(self):
        with self.assertRaises(GuildError):
            config.validate_project_config(
                {
                    "name": "acme",
                    "paths": ["/tmp/*"],
                    "github": {"repos": []},
                    "shared_areas": ["config/routes.rb"],
                    "shared_area_claim_ttl": "soon",
                }
            )


class LoadProjectUnknownProjectTests(unittest.TestCase):
    def test_unknown_project_lists_known_project_names(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "acme.json").write_text(
                json.dumps({"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}})
            )
            (directory / "zeta.json").write_text(
                json.dumps({"name": "zeta", "paths": ["/tmp/*"], "github": {"repos": []}})
            )
            with self.assertRaises(GuildError) as raised:
                config.load_project(directory, "ghost")
            self.assertEqual(
                raised.exception.message,
                "unknown project 'ghost': known projects are acme, zeta",
            )

    def test_unknown_project_with_no_projects_registered(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with self.assertRaises(GuildError) as raised:
                config.load_project(directory, "ghost")
            self.assertEqual(raised.exception.message, "unknown project 'ghost': known projects are none")


class RequireProjectUnknownProjectTests(unittest.TestCase):
    def test_no_match_lists_known_project_names(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "acme.json").write_text(
                json.dumps({"name": "acme", "paths": ["/tmp/_fixture/acme/*"], "github": {"repos": []}})
            )
            with self.assertRaises(GuildError) as raised:
                config.require_project(Path("/tmp/_fixture/other"), directory)
            self.assertIn("known projects are acme", raised.exception.message)


class ResolveProjectTests(unittest.TestCase):
    def test_matches_direct_child_of_glob(self):
        projects = [{"name": "acme", "paths": ["/tmp/_fixture/acme/*"]}]
        result = config.resolve_project(Path("/tmp/_fixture/acme/app"), projects)
        self.assertEqual(result, "acme")

    def test_matches_deep_descendant_via_ancestor(self):
        projects = [{"name": "acme", "paths": ["/tmp/_fixture/acme/app"]}]
        result = config.resolve_project(Path("/tmp/_fixture/acme/app/sub/dir"), projects)
        self.assertEqual(result, "acme")

    def test_returns_none_when_no_match(self):
        projects = [{"name": "acme", "paths": ["/tmp/_fixture/acme/*"]}]
        result = config.resolve_project(Path("/tmp/_fixture/other/app"), projects)
        self.assertIsNone(result)

    def test_first_match_wins_in_list_order(self):
        projects = [
            {"name": "first", "paths": ["/tmp/_fixture/acme/*"]},
            {"name": "second", "paths": ["/tmp/_fixture/acme/*"]},
        ]
        result = config.resolve_project(Path("/tmp/_fixture/acme/app"), projects)
        self.assertEqual(result, "first")


class LoadAllProjectsTests(unittest.TestCase):
    def test_loads_sorted_by_filename(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "zeta.json").write_text(
                json.dumps({"name": "zeta", "paths": ["/tmp/*"], "github": {"repos": []}})
            )
            (directory / "alpha.json").write_text(
                json.dumps({"name": "alpha", "paths": ["/tmp/*"], "github": {"repos": []}})
            )
            projects = config.load_all_projects(directory)
            self.assertEqual([p["name"] for p in projects], ["alpha", "zeta"])

    def test_returns_empty_list_for_missing_dir(self):
        self.assertEqual(config.load_all_projects(Path("/tmp/_does_not_exist_guild")), [])


class HandoffRetentionConfigTests(unittest.TestCase):
    def _data(self):
        return {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}}

    def _with(self, value):
        data = self._data()
        data["handoff_retention_days"] = value
        return data

    def test_absent_is_valid(self):
        config.validate_project_config(self._data())

    def test_positive_integers_up_to_limit_are_accepted(self):
        config.validate_project_config(self._with(30))
        config.validate_project_config(self._with(3650))

    def test_invalid_values_are_rejected(self):
        for value in (0, -1, True, "30", 4000, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(GuildError):
                    config.validate_project_config(self._with(value))


class MaxOpenPrsConfigTests(unittest.TestCase):
    key = "max_open_prs"

    def _with(self, value):
        return {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, self.key: value}

    def test_absent_is_valid(self):
        config.validate_project_config({"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}})

    def test_positive_integer_is_accepted(self):
        config.validate_project_config(self._with(2))

    def test_invalid_values_are_rejected(self):
        for value in (0, -1, True, "2", 1.5):
            with self.subTest(value=value):
                with self.assertRaises(GuildError):
                    config.validate_project_config(self._with(value))


class MaxOpenPrsPerPartyConfigTests(MaxOpenPrsConfigTests):
    key = "max_open_prs_per_party"


class RetiredDispatcherConfigTests(unittest.TestCase):
    def test_dispatcher_key_is_ignored(self):
        for block in ({"rules": {"ask_answered": "on"}}, ["x"], {"permission_mode": "acceptEdits"}):
            with self.subTest(block=block):
                config.validate_project_config(
                    {"name": "acme", "paths": ["/tmp/*"], "github": {"repos": []}, "dispatcher": block}
                )


if __name__ == "__main__":
    unittest.main()


class GlobalNameConfigTests(unittest.TestCase):
    def _load(self, text):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "guild.json"
            path.write_text(text)
            return config.load_global(path)

    def test_valid_name_is_kept(self):
        self.assertEqual(self._load('{"name": "forge-1"}')["name"], "forge-1")

    def test_name_is_optional(self):
        self.assertNotIn("name", self._load("{}"))

    def test_invalid_names_are_rejected(self):
        for text in ('{"name": "../x"}', '{"name": ""}', '{"name": 3}', '{"name": null}', '{"name": "a b"}'):
            with self.assertRaises(GuildError, msg=text):
                self._load(text)
