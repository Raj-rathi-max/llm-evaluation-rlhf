import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from evalstudio.server import create_app

class DemoTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "must-not-exist.sqlite"
        self.client = TestClient(create_app(db_path=self.db, demo_mode=True))
        c = self.client.get("/api/cases/EV-001").json()
        self.pair = {k:c[k] for k in ("response_a","response_b")}

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_demo_no_database(self):
        self.assertFalse(self.db.exists())
        self.assertTrue(self.client.get("/api/health").json()["demo_mode"])
        self.assertEqual(self.client.get("/api/stats").json()["total"],0)

    def test_demo_evaluation_available(self):
        self.assertEqual(self.client.post("/api/cases/EV-001/evaluate",json=self.pair).status_code,200)

    def test_demo_feedback_never_shared(self):
        response = self.client.post("/api/cases/EV-001/feedback",json={**self.pair,"preference":"A","confidence":3})
        self.assertEqual(response.status_code,403)
        self.assertEqual(self.client.get("/api/feedback").json(),[])
        self.assertEqual(self.client.get("/api/export/preferences").status_code,403)
        self.assertFalse(self.db.exists())

    def test_demo_paid_judge_disabled_even_if_key_exists(self):
        with patch("evalstudio.server.configured",return_value=True), patch("evalstudio.server.judge_pair") as judge:
            self.assertFalse(self.client.get("/api/health").json()["api_judge_enabled"])
            self.assertEqual(self.client.post("/api/cases/EV-001/judge",json=self.pair).status_code,403)
            judge.assert_not_called()

    def test_api_no_store_and_payload_cap(self):
        self.assertEqual(self.client.get("/api/stats").headers["cache-control"],"no-store")
        self.assertEqual(self.client.post("/api/cases/EV-001/evaluate",content="x"*256001).status_code,413)
