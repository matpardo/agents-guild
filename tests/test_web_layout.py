import re
import unittest

from tests import web_sources


def _pane_sections(html):
    match = re.search(r'<div class="pane">(.*?)</div>', html, re.DOTALL)
    return re.findall(r'<section id="([a-z-]+)"', match.group(1))


class BoardLayoutTests(unittest.TestCase):
    def setUp(self):
        self.html = (web_sources.WEB_DIR / "index.html").read_text()
        self.css = (web_sources.WEB_DIR / "app.css").read_text()
        self.js = web_sources.page_js("app.js")

    def test_pane_holds_every_section_in_view_order(self):
        self.assertEqual(
            _pane_sections(self.html),
            [
                "revive-starred",
                "stopped-sessions",
                "merge-queues",
                "asks",
                "done-adventurers",
                "parties",
                "ready-for-you",
                "ready-for-review",
                "answered-asks",
                "guild-tasks",
                "activity-chart",
                "progress",
                "daily-tasks",
                "memory",
                "adventurers",
                "health-jobs",
                "solo-players",
                "ideas",
                "quest-board",
                "officer",
                "triage",
                "dungeons",
                "notices",
                "raids",
                "drift",
                "projects",
                "realm",
                "move",
            ],
        )

    def test_today_puts_done_adventurers_after_the_merge_queue(self):
        order = dict(re.findall(r"\.view-today #([a-z-]+) \{\s*order: (\d+);", self.css))
        self.assertEqual(sorted(order, key=order.get), ["merge-queues", "answered-asks", "done-adventurers"])

    def test_sidebar_sits_beside_the_pane(self):
        main = re.search(r'<main id="board-main" hidden>(.*?)</main>', self.html, re.DOTALL).group(1)
        self.assertLess(main.index('<nav id="sidebar"'), main.index('<div class="pane">'))

    def test_state_filter_sits_in_the_pane_and_resources_in_the_header(self):
        header = re.search(r"<header>(.*?)</header>", self.html, re.DOTALL).group(1)
        pane = re.search(r'<div class="pane">(.*?)</main>', self.html, re.DOTALL).group(1)
        self.assertNotIn('id="state-filter"', header)
        self.assertIn('id="state-filter"', pane)
        self.assertLess(pane.index('id="state-filter"'), pane.index('<section id="merge-queues"'))
        self.assertIn('<section id="resources"', header)
        self.assertNotIn('id="party-filter"', self.html)
        self.assertNotIn('id="raid-filter"', self.html)
        self.assertIn(".header-row", self.css)

    def test_page_uses_the_full_width_and_stacks_on_narrow_screens(self):
        self.assertIn("max-width: none;", self.css)
        self.assertNotIn("max-width: 60rem", self.css)
        self.assertIn("grid-template-columns: 16rem minmax(0, 1fr);", self.css)
        self.assertIn("@media (min-width: 481px)", self.css)

    def test_notices_collapse_and_keep_their_state_across_refreshes(self):
        self.assertIn("noticesOpen: true", self.js)
        self.assertIn("details.open = state.noticesOpen", self.js)
        self.assertIn("state.noticesOpen = details.open", self.js)


class PrBlockUiTests(unittest.TestCase):
    def setUp(self):
        self.js = web_sources.page_js("app.js")

    def test_pr_card_has_block_and_unblock_actions(self):
        for token in (
            '"Block manually"',
            '"Unblock"',
            '"Relink"',
            '"Untrack"',
            '"relink"',
            '"untrack"',
            "/api/prs/",
            "pr.blocked_external",
            "BLOCKED_EXTERNAL_TEXT",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.js)

    def test_pr_card_renders_review_pills_and_stacked_base(self):
        for token in ("pr.review_reasons", "pr.base_branch", "DEFAULT_BRANCHES", '"on " + pr.base_branch'):
            with self.subTest(token=token):
                self.assertIn(token, self.js)

    def test_queue_entries_render_the_blocked_external_pill(self):
        self.assertIn('label === "blocked-external"', self.js)
