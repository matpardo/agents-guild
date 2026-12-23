import json

from tests.test_web_write import WebWriteTestCase

_FUTURE = "2099-01-01"


class WebOfficerRouteTests(WebWriteTestCase):
    def _officer(self):
        response, body = self._get("/api/board", self._host())
        return json.loads(body)["officer"]

    def _officer_post(self, action, data):
        return self._post_json("/api/officer/" + action, self._good_headers(), data)

    def test_keep_then_unkeep(self):
        response, payload = self._officer_post("keep", {"party": "alpha", "reason": "vendor", "until": _FUTURE})
        self.assertEqual(response.status, 200, payload)
        self.assertEqual(self._officer()["keeps"][0]["party"], "alpha")
        response, payload = self._officer_post("unkeep", {"party": "alpha"})
        self.assertEqual(response.status, 200, payload)
        self.assertEqual(self._officer()["keeps"], [])

    def test_missing_token_is_403_for_every_route(self):
        for action in ("keep", "unkeep", "resolve", "reopen"):
            headers = self._good_headers()
            del headers["X-Guild-Token"]
            response, payload = self._post_json("/api/officer/" + action, headers, {})
            self.assertEqual(response.status, 403, action)

    def test_non_string_fields_are_400(self):
        bodies = {
            "keep": {"party": "alpha", "reason": 3, "until": _FUTURE},
            "unkeep": {"party": 1},
            "resolve": {"ref": "adventurer:1"},
            "reopen": {"ref": None},
        }
        for action, data in bodies.items():
            response, payload = self._officer_post(action, data)
            self.assertEqual(response.status, 400, action)

    def test_bad_ref_and_unknown_party_are_422(self):
        self.assertEqual(self._officer_post("resolve", {"ref": "nope", "reason": "x"})[0].status, 422)
        self.assertEqual(self._officer_post("reopen", {"ref": "adventurer:9"})[0].status, 422)
        self.assertEqual(self._officer_post("keep", {"party": "ghost", "reason": "x", "until": _FUTURE})[0].status, 422)
        self.assertEqual(
            self._officer_post("keep", {"party": "alpha", "reason": "x", "until": "2000-01-01"})[0].status, 422
        )
