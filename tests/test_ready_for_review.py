import sqlite3

from tests.test_ready_for_you import ReadyForYouTestCase

_PENDING = [{"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": ""}]


class ReadyForReviewTestCase(ReadyForYouTestCase):
    def update_prs(self, assignments):
        conn = sqlite3.connect(str(self.data_home / "guild" / "guild.db"))
        conn.execute("UPDATE prs SET " + assignments)
        conn.commit()
        conn.close()

    def review_refs(self):
        return [item["ref"] for item in self.model()["ready_for_review"]]

    def review_section(self, argv):
        out = self.board(argv)
        start = out.index("READY FOR REVIEW")
        end = out.find("\n\n", start)
        return out[start:] if end == -1 else out[start:end]


class ModelTests(ReadyForReviewTestCase):
    def test_empty_when_no_pr_is_tracked(self):
        self.assertEqual(self.model()["ready_for_review"], [])

    def test_draft_is_excluded(self):
        self.track("sess-1", 1, "qa/T01", "draft")
        self.sync_gh("sess-1")
        self.assertEqual(self.review_refs(), [])

    def test_prs_listed_for_you_are_excluded(self):
        self.track_ready("sess-1", 1, "qa/T01")
        self.sync_gh("sess-1")
        self.assertEqual(self.web_refs(), ["acme/app#1"])
        self.assertEqual(self.review_refs(), [])

    def test_ready_pr_that_is_not_human_ready_is_listed_with_its_missing_reasons(self):
        self.track_ready("sess-1", 1, "qa/T01", title="Add\nthing", statusCheckRollup=_PENDING)
        self.sync_gh("sess-1")
        self.assertEqual(self.web_refs(), [])
        self.assertEqual(
            self.model()["ready_for_review"],
            [
                {
                    "ref": "acme/app#1",
                    "title": "Add thing",
                    "url": "https://github.com/acme/app/pull/1",
                    "party": "alpha",
                    "owner": "alpha",
                    "human_state": "waiting",
                    "missing": ["checks pending (1)"],
                    "checks": "1 pending",
                }
            ],
        )

    def test_adventurer_pr_gets_an_owner_label(self):
        self.track_ready("sess-1", 1, "qa/T01", statusCheckRollup=_PENDING)
        self.sync_gh("sess-1")
        self.update_prs("party = '', adventurer = 7, task_quest = NULL, task_tid = NULL")
        item = self.model()["ready_for_review"][0]
        self.assertEqual((item["party"], item["owner"]), (None, "adventurer 7"))

    def test_merged_pr_is_excluded(self):
        self.track_ready("sess-1", 1, "qa/T01", statusCheckRollup=_PENDING)
        self.sync_gh("sess-1")
        self.update_prs("lifecycle = 'merged'")
        self.assertEqual(self.review_refs(), [])


class CliSectionTests(ReadyForReviewTestCase):
    def track_waiting(self):
        self.track_ready("sess-1", 1, "qa/T01", title="First", statusCheckRollup=_PENDING)
        self.track_ready("sess-2", 2, "qb/T01", title="Second", statusCheckRollup=_PENDING)
        self.sync_gh("sess-1")

    def test_nothing(self):
        self.assertIn("READY FOR REVIEW · nothing", self.board([]))

    def test_section_follows_ready_for_you(self):
        self.track_waiting()
        out = self.board([])
        self.assertLess(out.index("READY FOR YOU"), out.index("READY FOR REVIEW"))

    def test_lines_show_owner_state_and_missing(self):
        self.track_waiting()
        section = self.review_section([])
        self.assertIn("READY FOR REVIEW · 2", section)
        self.assertIn("  acme/app#1 First · alpha · waiting", section)
        self.assertIn("    missing: checks pending (1)", section)

    def test_party_filter(self):
        self.track_waiting()
        section = self.review_section(["--party", "beta"])
        self.assertIn("acme/app#2", section)
        self.assertNotIn("acme/app#1", section)

    def test_raid_filter(self):
        self.track_waiting()
        self.run_cli(["raid", "join", "ci", "--until-leave"], "sess-2", self.repo_dir)
        section = self.review_section(["--raid", "ci"])
        self.assertIn("acme/app#2", section)
        self.assertNotIn("acme/app#1", section)
