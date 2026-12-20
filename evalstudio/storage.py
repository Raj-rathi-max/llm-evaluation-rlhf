"""Local SQLite feedback store and preference dataset export."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


class FeedbackStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY, case_id TEXT NOT NULL, prompt TEXT NOT NULL,
                response_a TEXT NOT NULL, response_b TEXT NOT NULL, preference TEXT NOT NULL
                CHECK(preference IN ('A','B','tie','skip')), confidence INTEGER NOT NULL
                CHECK(confidence BETWEEN 1 AND 5), notes TEXT NOT NULL, created_at TEXT NOT NULL,
                score_a REAL NOT NULL, score_b REAL NOT NULL, blind INTEGER NOT NULL)""")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, case, payload, evaluated):
        with self.connect() as db:
            cursor = db.execute("""INSERT INTO feedback
              (case_id,prompt,response_a,response_b,preference,confidence,notes,created_at,score_a,score_b,blind)
              VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (case["id"], case["prompt"], payload.response_a, payload.response_b,
               payload.preference, payload.confidence, payload.notes,
               datetime.now(timezone.utc).isoformat(), evaluated["a"]["score"],
               evaluated["b"]["score"], int(payload.blind)))
            return cursor.lastrowid

    def list(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM feedback ORDER BY id DESC")]

    def stats(self):
        rows = self.list()
        counts = {p: sum(r["preference"] == p for r in rows) for p in ("A", "B", "tie", "skip")}
        return {"total": len(rows), "reviewed_cases": len({r["case_id"] for r in rows if r["preference"] != "skip"}),
                "counts": counts, "exportable": counts["A"] + counts["B"]}

    def export(self, kind="preferences"):
        rows = self.list()
        if kind == "preferences":
            rows = [{"prompt": r["prompt"], "chosen": r["response_a"] if r["preference"] == "A" else r["response_b"],
                     "rejected": r["response_b"] if r["preference"] == "A" else r["response_a"],
                     "metadata": {"case_id": r["case_id"], "feedback_id": r["id"],
                                  "confidence": r["confidence"], "source": "human_review"}}
                    for r in rows if r["preference"] in {"A", "B"}]
        return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
