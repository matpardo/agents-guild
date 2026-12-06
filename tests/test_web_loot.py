import json

from tests.test_web_write import WebWriteTestCase

_DUNGEON = {"project": "acme", "slug": "d", "title": "Payments", "goal": "Ship", "done_when": "All merged"}


class WebLootTests(WebWriteTestCase):
    def _board(self):
        return json.loads(self._get("/api/board", self._host())[1])

    def _post_ok(self, path, data):
        response, payload = self._post_json(path, self._good_headers(), data)
        self.assertEqual(response.status, 200, payload)

    def _status(self, path, data):
        return self._post_json(path, self._good_headers(), data)[0].status

    def _dungeon_loot(self):
        return self._board()["dungeons"][0]["loot"]

    def _add_dungeon(self):
        self._post_ok("/api/dungeons/add", _DUNGEON)

    def _add_quest(self):
        code, out, err = self.run_cli(
            ["quest", "add", "pre", "--open", "--no-epic", "--title", "Pre", "--tasks", "T01", "--titles", "First"],
            None,
            self.repo_dir,
        )
        self.assertEqual(code, 0, err)

    def test_add_set_and_discard_dungeon_loot(self):
        self._add_dungeon()
        self._post_ok("/api/loot/add", {"owner": "dungeon:d", "kind": "delivers", "text": "Report"})
        entry = self._dungeon_loot()[0]
        self.assertEqual((entry["kind"], entry["text"], entry["state"]), ("delivers", "Report", "promised"))
        self._post_ok("/api/loot/{}/set".format(entry["id"]), {"state": "dropped"})
        self.assertEqual(self._dungeon_loot()[0]["state"], "dropped")
        self._post_ok("/api/loot/{}/discard".format(entry["id"]), {"reason": "stale"})
        self.assertEqual(self._dungeon_loot(), [])

    def test_open_quest_lists_its_loot_and_refuses_set(self):
        self._add_quest()
        self._post_ok("/api/loot/add", {"owner": "quest:pre", "kind": "unlocks", "text": "Faster"})
        quest = self._board()["quest_boards"][0]["open_quests"][0]
        self.assertEqual([(e["kind"], e["state"]) for e in quest["loot"]], [("unlocks", "promised")])
        self.assertEqual(self._status("/api/loot/{}/set".format(quest["loot"][0]["id"]), {"state": "dropped"}), 422)

    def test_missing_token_is_403_for_every_endpoint(self):
        self._add_dungeon()
        headers = self._good_headers()
        del headers["X-Guild-Token"]
        for path, data in (
            ("/api/loot/add", {"owner": "dungeon:d", "kind": "delivers", "text": "x"}),
            ("/api/loot/1/set", {"state": "dropped"}),
            ("/api/loot/1/discard", {"reason": "x"}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self._post_json(path, headers, data)[0].status, 403)
        self.assertEqual(self._dungeon_loot(), [])

    def test_refusals_are_422(self):
        self._add_dungeon()
        self.assertEqual(
            self._status("/api/loot/add", {"owner": "dungeon:ghost", "kind": "delivers", "text": "x"}), 422
        )
        self.assertEqual(self._status("/api/loot/add", {"owner": "dungeon:d", "kind": "bad", "text": "x"}), 422)
        self.assertEqual(self._status("/api/loot/add", {"owner": "dungeon:d", "kind": "delivers", "text": " "}), 422)
        self.assertEqual(self._status("/api/loot/99/set", {"state": "dropped"}), 422)
        self.assertEqual(self._status("/api/loot/99/discard", {"reason": "x"}), 422)

    def test_bad_payload_types_are_400(self):
        for path, data in (
            ("/api/loot/add", {"owner": "dungeon:d", "kind": "delivers", "text": 1}),
            ("/api/loot/1/set", {"state": None}),
            ("/api/loot/1/discard", {}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self._status(path, data), 400)
