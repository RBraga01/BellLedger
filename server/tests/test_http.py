import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from server.app import create_app
from server.watch import Watch
from test_watch import Market


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        assets = root / "dist"
        assets.mkdir()
        (assets / "index.html").write_text("<title>BellLedger</title>", encoding="utf8")
        self.market = Market()
        app = create_app(Watch(root / "data", self.market.connect), assets)
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8787"))

    def test_static_entry_and_api_routes(self):
        response = self.client.get("/")
        self.assertEqual(response.text, "<title>BellLedger</title>")
        state = self.client.get("/api/watch")
        self.assertEqual(state.json()["state"], "idle")
        self.assertEqual(state.headers["cache-control"], "no-store")

    def test_open_start_stop_and_invalid_input(self):
        response = self.client.post("/api/watch/start", json={"symbol": "BTC-USDT"},
                                    headers={"Origin": "http://127.0.0.1:5173"})
        self.assertEqual(response.json()["ack"], "subscribe")
        self.assertEqual(self.client.post("/api/watch/start", json={"symbol": "ETH-USDT"}).status_code, 409)
        self.assertEqual(self.client.post("/api/watch/stop", json={}).json()["ack"], "unsubscribe")
        self.assertEqual(self.client.post("/api/watch/start", json={}).status_code, 422)

    def test_untrusted_host_origin_and_plain_form_rejected(self):
        self.assertEqual(self.client.get("/api/watch", headers={"Host": "remote.invalid"}).status_code, 403)
        for origin in ["https://foreign.invalid", "null"]:
            response = self.client.post("/api/watch/stop", json={}, headers={"Origin": origin})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post("/api/watch/stop", data={"test": "1"}).status_code, 415)
        self.assertEqual(self.market.requests, [])
