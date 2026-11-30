import json

from tests.test_web_write import WebWriteTestCase


class WebPartyStarTests(WebWriteTestCase):
    def _party(self, name):
        response, body = self._get("/api/board", self._host())
        return next(party for party in json.loads(body)["parties"] if party["name"] == name)

    def _star_post(self, party, action):
        return self._post_json("/api/parties/{}/{}".format(party, action), self._good_headers(), {})

    def test_star_then_unstar_toggles_the_model(self):
        self.assertFalse(self._party("alpha")["starred"])
        response, payload = self._star_post("alpha", "star")
        self.assertEqual(response.status, 200, payload)
        self.assertTrue(self._party("alpha")["starred"])
        response, payload = self._star_post("alpha", "unstar")
        self.assertEqual(response.status, 200, payload)
        self.assertFalse(self._party("alpha")["starred"])

    def test_unstar_when_not_starred_is_422(self):
        response, payload = self._star_post("alpha", "unstar")
        self.assertEqual(response.status, 422)
        self.assertIn("not starred", self._error(payload))

    def test_unknown_party_is_422(self):
        response, payload = self._star_post("ghost", "star")
        self.assertEqual(response.status, 422)

    def test_missing_token_is_403(self):
        headers = self._good_headers()
        del headers["X-Guild-Token"]
        response, payload = self._post_json("/api/parties/alpha/star", headers, {})
        self.assertEqual(response.status, 403)
