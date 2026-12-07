import unittest

from guild import dungeon_render


def _node(kind, ref, state, title=None, owner="alpha", **overrides):
    node = {
        "kind": kind,
        "ref": ref,
        "title": ref if title is None else title,
        "note": None,
        "state": state,
        "owner": owner,
        "asks": [],
        "next_step": None,
        "progress": None,
        "added_by": None,
        "added_at": None,
        "loot": [],
        "after": None,
        "children": [],
    }
    node.update(overrides)
    return node


def _tree(nodes):
    return {
        "slug": "d",
        "project": "acme",
        "title": "Payments",
        "goal": "g",
        "done_when": "w",
        "state": "open",
        "counts": {
            "total": len(nodes),
            "done": 0,
            "doing": 0,
            "blocked": 0,
            "waiting": 0,
            "todo": 0,
            "unknown": 0,
            "no_owner": 0,
        },
        "loot": [],
        "loot_counts": {},
        "verdict": {"mode": "parallel", "reason": "r"},
        "nodes": nodes,
    }


class RenderTests(unittest.TestCase):
    def lines(self, nodes, color=False, open_only=False):
        return dungeon_render.render(_tree(nodes), color, open_only)[5:]

    def test_glyph_per_state(self):
        nodes = [_node("pr", "o/r#{}".format(i), state) for i, state in enumerate(dungeon_render.GLYPHS)]
        glyphs = [line.split(" ")[1] for line in self.lines(nodes)]
        self.assertEqual(glyphs, list(dungeon_render.GLYPHS.values()))

    def test_header_matches_the_flat_view(self):
        self.assertEqual(
            dungeon_render.render(_tree([]), False, False),
            [
                "dungeon d (acme, open): Payments",
                "goal: g",
                "done when: w",
                "progress: none linked",
                "verdict: run in parallel — r",
            ],
        )

    def test_quest_label_and_loot_block(self):
        entry = {"id": 1, "kind": "unlocks", "text": "reports", "state": "dropped", "source": "quest:q"}
        node = _node("quest", "q", "done", loot=[entry])
        tree = _tree([node])
        tree["loot"] = [entry, dict(entry, id=2, kind="delivers", text="flow", state="promised", source="dungeon")]
        lines = dungeon_render.render(tree, False, False)
        self.assertIn("loot 1/1", lines[5])
        self.assertEqual(
            lines[6:], ["Loot", "  unlocks", "    ◆ reports [quest:q]", "  delivers", "    ◇ flow [dungeon]"]
        )

    def test_label_has_title_owner_progress_asks_and_next_step(self):
        node = _node(
            "quest",
            "demo",
            "doing",
            title="Demo",
            progress={"done": 1, "total": 3},
            asks=[4, 5],
            next_step="ask #4 open",
        )
        self.assertEqual(self.lines([node]), ["└── ▶ quest demo: Demo [alpha] 1/3 ask #4 #5 — ask #4 open"])

    def test_unknown_piece_does_not_repeat_the_ref(self):
        self.assertEqual(self.lines([_node("card", "ABC-1", "unknown", owner=None)]), ["└── ? card ABC-1"])

    def test_no_owner_marker_only_for_owned_kinds(self):
        lines = self.lines([_node("epic", "e", "todo", owner=None), _node("item", "i", "todo", owner=None)])
        self.assertTrue(lines[0].endswith("epic e [no owner]"))
        self.assertTrue(lines[1].endswith("item i"))

    def test_item_note_is_the_detail(self):
        line = self.lines([_node("item", "docs", "todo", title="Write docs", owner=None, note="Write docs")])[0]
        self.assertEqual(line, "└── ○ item docs: Write docs")

    def test_connectors_nest_with_last_branch(self):
        quest = _node(
            "quest",
            "q",
            "doing",
            children=[_node("task", "q/T01", "done"), _node("task", "q/T02", "todo")],
        )
        epic = _node("epic", "e", "todo", children=[_node("task", "e/T01", "todo")])
        self.assertEqual(
            self.lines([quest, epic]),
            [
                "├── ▶ quest q [alpha]",
                "│   ├── ✓ task q/T01 [alpha]",
                "│   └── ○ task q/T02 [alpha]",
                "└── ○ epic e [alpha]",
                "    └── ○ task e/T01 [alpha]",
            ],
        )

    def test_open_only_hides_done_branch_and_fixes_last_connector(self):
        done = _node("quest", "q", "done", children=[_node("task", "q/T01", "done")])
        parent = _node(
            "epic",
            "e",
            "doing",
            children=[_node("task", "e/T01", "todo"), _node("task", "e/T02", "done")],
        )
        self.assertEqual(
            self.lines([done, parent], open_only=True),
            ["└── ▶ epic e [alpha]", "    └── ○ task e/T01 [alpha]"],
        )

    def test_color_adds_escapes_only_when_asked(self):
        nodes = [_node("pr", "o/r#1", "blocked")]
        self.assertNotIn("\x1b", "".join(self.lines(nodes, color=False)))
        self.assertIn("\x1b[31m✗\x1b[0m", self.lines(nodes, color=True)[0])

    def test_control_sequences_in_free_text_are_stripped(self):
        node = _node("quest", "q", "todo", title="Evil\x1b[31m title\x07", owner="al\x1bpha")
        line = self.lines([node], color=False)[0]
        self.assertNotIn("\x1b", line)
        self.assertNotIn("\x07", line)
        self.assertEqual(line, "└── ○ quest q: Evil title [alpha]")


if __name__ == "__main__":
    unittest.main()


class VerdictAndAfterTests(unittest.TestCase):
    def test_verdict_line_names_the_mode_and_reason(self):
        raid = {"mode": "raid", "reason": "quest b runs after quest a"}
        self.assertEqual(dungeon_render.verdict_line(raid), "verdict: raid — quest b runs after quest a")

    def test_label_names_the_predecessor(self):
        lines = dungeon_render.render(_tree([_node("quest", "b", "todo", after="a")]), False, False)
        self.assertEqual(lines[5], "└── ○ quest b [alpha] after a")
