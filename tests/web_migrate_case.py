import http.client
import json
import threading
import time

from guild import webserver

_DEADLINE_SECONDS = 30


class WebMigrateMixin:
    def serve(self):
        self.server = webserver.start(0, self.root / "web-state")
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self._close_server, thread)

    def _close_server(self, thread):
        self.wait_until_idle()
        self.server.shutdown()
        thread.join(timeout=5)
        self.server.server_close()

    def headers(self):
        address = "127.0.0.1:{}".format(self.server.server_address[1])
        return {
            "Host": address,
            "Origin": "http://" + address,
            "X-Guild-Token": self.server.session_token,
            "Content-Type": "application/json",
        }

    def request(self, method, path, headers, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def post(self, action, payload):
        status, body = self.request("POST", "/api/migrate/" + action, self.headers(), json.dumps(payload))
        return status, json.loads(body)

    def board(self):
        status, body = self.request("GET", "/api/board", self.headers(), None)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def wait_until_idle(self):
        deadline = time.monotonic() + _DEADLINE_SECONDS
        while any(job is not None and job["running"] for job in self.server.migrations.snapshot().values()):
            self.assertLess(time.monotonic(), deadline, "the migration job did not end")
            time.sleep(0.02)

    def finish(self, action, payload):
        status, body = self.post(action, payload)
        self.assertEqual(status, 200, body)
        self.wait_until_idle()
        return self.board()["migration"]["export" if action == "export" else "import"]

    def export_by_web(self):
        return self.finish("export", {"folder": str(self.package), "allow_live": False})

    def preview(self, renames):
        return self.finish("preview", {"folder": str(self.package), "renames": renames})

    def apply(self, renames, word, plan):
        payload = {"folder": str(self.package), "renames": renames, "confirm": word, "plan": plan}
        return self.finish("import", payload)
