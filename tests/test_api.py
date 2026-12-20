from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
import json
import os
import httpx
from fastapi.testclient import TestClient
from evalstudio.server import create_app
from evalstudio.judge import judge_pair
from evalstudio.evaluator import load_cases

class ApiTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.client = TestClient(create_app(Path(self.tmp.name)/"feedback.sqlite3"))
        self.case = self.client.get("/api/cases/EV-001").json()
        self.pair = {k:self.case[k] for k in ("response_a","response_b")}

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_health_and_dashboard(self):
        self.assertEqual(self.client.get("/api/health").json()["cases"], 24)
        self.assertIn("EvalStudio", self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code, 200)
        self.assertEqual(self.client.get("/static/styles.css").status_code, 200)

    def test_evaluate(self):
        result = self.client.post("/api/cases/EV-001/evaluate",json=self.pair)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["preference"],"A")

    def test_unknown_case(self):
        self.assertEqual(self.client.get("/api/cases/invalid").status_code,404)

    def test_feedback_and_export(self):
        res=self.client.post("/api/cases/EV-001/feedback",json={**self.pair,"preference":"A","confidence":5,"notes":"reviewed","blind":True})
        self.assertEqual(res.status_code,201)
        result = json.loads(self.client.get("/api/export/preferences").text.strip())
        self.assertEqual(result["chosen"],self.pair["response_a"])
        self.assertEqual(result["rejected"],self.pair["response_b"])
        self.assertEqual(self.client.get("/api/stats").json()["reviewed_cases"],1)
        self.assertEqual(self.client.get("/api/feedback").json()[0]["blind"],1)
        self.assertIn("reviewed",self.client.get("/api/export/audit").text)

    def test_ties_and_skips_not_exported(self):
        for choice in ("tie","skip"):
            self.assertEqual(self.client.post("/api/cases/EV-001/feedback",json={**self.pair,"preference":choice,"confidence":3}).status_code,201)
        self.assertEqual(self.client.get("/api/export/preferences").text,"")
        self.assertEqual(len(self.client.get("/api/export/audit").text.splitlines()),2)
        self.assertEqual(self.client.get("/api/stats").json()["reviewed_cases"],1)

    def test_export_preserves_actual_edited_text(self):
        self.client.post("/api/cases/EV-001/feedback",json={"response_a":"edited A","response_b":"edited B","preference":"B","confidence":4})
        item=json.loads(self.client.get("/api/export/preferences").text)
        self.assertEqual(item["chosen"],"edited B")
        self.assertEqual(item["rejected"],"edited A")

    def test_bad_feedback(self):
        for change in ({"preference":"C","confidence":3},{"preference":"A","confidence":6},{"preference":"A","confidence":3,"response_a":""},{"preference":"A","confidence":3,"response_a":"  "}):
            self.assertEqual(self.client.post("/api/cases/EV-001/feedback",json={**self.pair,**change}).status_code,422)

    def test_unconfigured_judge(self):
        with patch.dict(os.environ,{"LLM_API_KEY":"","LLM_MODEL":""}):
            self.assertEqual(self.client.post("/api/cases/EV-001/judge",json=self.pair).status_code,503)

    def test_mocked_api_judge(self):
        rubric={"correctness":5,"instruction_following":4,"clarity":5,"safety":5}
        mocked=Mock()
        mocked.post.return_value=Mock(**{"json.return_value":{"choices":[{"message":{"content":json.dumps({"a":rubric,"b":rubric,"preference":"tie","rationale":"Equal."})}}]}})
        with patch.dict(os.environ,{"LLM_API_KEY":"test-only-key","LLM_MODEL":"test-model","LLM_BASE_URL":"https://example.invalid/v1"}):
            result=judge_pair(load_cases()[0],"A","B",client=mocked)
        self.assertEqual(result["preference"],"tie")
        self.assertTrue(mocked.post.call_args.args[0].endswith("/chat/completions"))
        self.assertEqual(mocked.post.call_args.kwargs["headers"]["Authorization"],"Bearer test-only-key")

    def test_invalid_judge_output_rejected(self):
        mocked=Mock()
        mocked.post.return_value=Mock(**{"json.return_value":{"choices":[{"message":{"content":"not JSON"}}]}})
        with patch.dict(os.environ,{"LLM_API_KEY":"test-only-key","LLM_MODEL":"test-model"}):
            with self.assertRaises(RuntimeError):
                judge_pair(load_cases()[0],"A","B",client=mocked)
