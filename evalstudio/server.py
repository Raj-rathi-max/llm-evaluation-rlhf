"""FastAPI API and local dashboard. Run: python -m evalstudio.server."""
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from .evaluator import ROOT, load_cases, evaluate_pair, benchmark
from .storage import FeedbackStore
from .judge import configured, judge_pair

class Pair(BaseModel):
    response_a: str = Field(min_length=1, max_length=20000)
    response_b: str = Field(min_length=1, max_length=20000)

    @field_validator("response_a", "response_b")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Candidate response cannot be blank")
        return value

class Feedback(Pair):
    preference: Literal["A", "B", "tie", "skip"]
    confidence: int = Field(ge=1, le=5)
    notes: str = Field(default="", max_length=4000)
    blind: bool = False

def create_app(db_path=None):
    app = FastAPI(title="EvalStudio", version="1.0.0", description="Local LLM comparison and preference data lab")
    cases = load_cases()
    lookup = {c["id"]: c for c in cases}
    store = FeedbackStore(db_path or os.getenv("EVAL_DB_PATH", str(ROOT / "runtime/feedback.sqlite3")))
    app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")

    def get_case(case_id):
        if case_id not in lookup:
            raise HTTPException(404, "Unknown case")
        return lookup[case_id]

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(ROOT / "web/index.html")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "cases": len(cases), "api_judge_enabled": configured()}

    @app.get("/api/cases")
    def list_cases():
        return [{**{k: c[k] for k in ("id", "title", "category", "difficulty")}} for c in cases]

    @app.get("/api/cases/{case_id}")
    def detail(case_id: str):
        return get_case(case_id)

    @app.post("/api/cases/{case_id}/evaluate")
    def evaluate(case_id: str, pair: Pair):
        return evaluate_pair(get_case(case_id), pair.response_a, pair.response_b)

    @app.post("/api/cases/{case_id}/judge")
    def judge(case_id: str, pair: Pair):
        case = get_case(case_id)
        try:
            return judge_pair(case, pair.response_a, pair.response_b)
        except RuntimeError as exc:
            raise HTTPException(503 if not configured() else 502, str(exc)) from exc

    @app.post("/api/cases/{case_id}/feedback", status_code=201)
    def feedback(case_id: str, item: Feedback):
        case = get_case(case_id)
        result = evaluate_pair(case, item.response_a, item.response_b)
        return {"id": store.save(case, item, result), "stats": store.stats()}

    @app.get("/api/feedback")
    def feedback_list():
        return store.list()

    @app.get("/api/stats")
    def stats():
        return {**store.stats(), "benchmark": benchmark(cases), "api_judge_enabled": configured()}

    @app.get("/api/export/{kind}")
    def export(kind: Literal["preferences", "audit"]):
        return Response(store.export(kind), media_type="application/x-ndjson",
                        headers={"Content-Disposition": f'attachment; filename="{kind}.jsonl"'})
    return app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
