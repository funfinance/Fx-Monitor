import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["DB_PATH"] = os.path.join(tempfile.gettempdir(), "fx_monitor_test.db")

from fastapi.testclient import TestClient
import db.database as database
import main
from routers.alerts import is_safe_push_endpoint


class FxMonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        database.DB_PATH = self.tmp.name
        self.client_cm = TestClient(main.app)
        self.client = self.client_cm.__enter__()

    def tearDown(self):
        self.client_cm.__exit__(None, None, None)
        for ext in ("", "-wal", "-shm"):
            p = self.tmp.name + ext
            if os.path.exists(p):
                os.remove(p)

    def test_push_endpoint_ssrf_guard(self):
        self.assertTrue(is_safe_push_endpoint("https://fcm.googleapis.com/fcm/send/abc"))
        self.assertTrue(is_safe_push_endpoint("https://web.push.apple.com/Qxyz"))
        self.assertFalse(is_safe_push_endpoint("http://fcm.googleapis.com/fcm/send/abc"))
        self.assertFalse(is_safe_push_endpoint("https://127.0.0.1/hook"))
        self.assertFalse(is_safe_push_endpoint("https://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_safe_push_endpoint("https://10.0.0.1/internal"))
        self.assertFalse(is_safe_push_endpoint("https://localhost/hook"))
        self.assertFalse(is_safe_push_endpoint("https://printer.local/hook"))

    def test_subscribe_validation_and_ownership(self):
        ep_a = "https://fcm.googleapis.com/fcm/send/user-a"
        ep_b = "https://fcm.googleapis.com/fcm/send/user-b"

        # Reject private SSRF endpoint
        r = self.client.post("/api/subscribe", json={
            "endpoint": "https://127.0.0.1:8080/ssrf", "p256dh": "k1", "auth": "a1",
            "base": "USD", "quote": "JPY", "direction": "below", "target_rate": 145.0,
        })
        self.assertEqual(r.status_code, 422)

        # Reject base == quote
        r = self.client.post("/api/subscribe", json={
            "endpoint": ep_a, "p256dh": "k1", "auth": "a1",
            "base": "USD", "quote": "USD", "direction": "below", "target_rate": 1.0,
        })
        self.assertEqual(r.status_code, 422)

        # Create alert for user A
        r = self.client.post("/api/subscribe", json={
            "endpoint": ep_a, "p256dh": "k1", "auth": "a1",
            "base": "USD", "quote": "JPY", "direction": "below", "target_rate": 145.0,
        })
        self.assertEqual(r.status_code, 200)
        alert_id = r.json()["id"]

        # Key rotation upsert succeeds for same endpoint
        r = self.client.post("/api/subscribe", json={
            "endpoint": ep_a, "p256dh": "k2", "auth": "a2",
            "base": "EUR", "quote": "JPY", "direction": "above", "target_rate": 170.0,
        })
        self.assertEqual(r.status_code, 200)

        # Missing endpoint header -> 400
        self.assertEqual(self.client.delete(f"/api/alerts/{alert_id}").status_code, 400)
        # User B cannot delete or reactivate user A's alert -> 404
        self.assertEqual(self.client.delete(f"/api/alerts/{alert_id}", headers={"X-Push-Endpoint": ep_b}).status_code, 404)
        self.assertEqual(self.client.post(f"/api/alerts/{alert_id}/reactivate", headers={"X-Push-Endpoint": ep_b}).status_code, 404)
        # User A can reactivate and delete own alert
        self.assertEqual(self.client.post(f"/api/alerts/{alert_id}/reactivate", headers={"X-Push-Endpoint": ep_a}).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/alerts/{alert_id}", headers={"X-Push-Endpoint": ep_a}).status_code, 200)

    def test_same_currency_and_reversed_dates(self):
        r = self.client.get("/api/rate?base=USD&quote=USD&source=Frankfurter")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"base": "USD", "quote": "USD", "rate": 1.0})

        r = self.client.get("/api/history?base=USD&quote=JPY&start=2025-05-10&end=2025-05-01&source=Frankfurter")
        self.assertEqual(r.status_code, 400)

        r = self.client.get("/api/history?base=USD&quote=USD&start=2025-05-01&end=2025-05-02&source=Frankfurter")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 2)

    def test_proxy_ip_not_trusted_by_default(self):
        class DummyReq:
            headers = {"CF-Connecting-IP": "1.2.3.4"}
            client = type("C", (), {"host": "10.0.0.9"})()

        with patch.object(main, "_TRUST_PROXY", False):
            self.assertEqual(main._get_real_ip(DummyReq()), "10.0.0.9")
        with patch.object(main, "_TRUST_PROXY", True):
            self.assertEqual(main._get_real_ip(DummyReq()), "1.2.3.4")


if __name__ == "__main__":
    unittest.main()
