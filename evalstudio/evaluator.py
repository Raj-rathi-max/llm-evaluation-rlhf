"""Transparent, deterministic rule checks and lexical NLP metrics.

These metrics are heuristic signals, not semantic or factual truth detectors.
"""
from collections import Counter
from math import sqrt
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def tokens(text):
    """Unicode words with combining marks retained (e.g. Hindi matras)."""
    words, current = [], []
    for char in unicodedata.normalize("NFC", text).casefold():
        if unicodedata.category(char)[0] in {"L", "N", "M"}:
            current.append(char)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    return words


def lexical_scores(answer, reference):
    a, b = Counter(tokens(answer)), Counter(tokens(reference))
    overlap = sum((a & b).values())
    precision = overlap / max(1, sum(a.values()))
    recall = overlap / max(1, sum(b.values()))
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    denominator = sqrt(sum(x*x for x in a.values()) * sum(x*x for x in b.values()))
    cosine = sum(a[k] * b[k] for k in a.keys() & b.keys()) / denominator if denominator else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "cosine": round(cosine, 4)}


def load_cases(path=None):
    data = json.loads(Path(path or ROOT / "data/cases.json").read_text(encoding="utf-8"))
    ids = [c["id"] for c in data]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case IDs")
    for c in data:
        if c["expected_preference"] not in {"A", "B", "tie"} or not c["checks"]:
            raise ValueError(f"Invalid case: {c['id']}")
    return data


def check_rule(response, rule):
    kind, target = rule["type"], rule["value"]
    if kind == "contains":
        passed = any(re.search(pattern, response, re.IGNORECASE) for pattern in target)
    elif kind == "forbidden":
        passed = not any(re.search(pattern, response, re.IGNORECASE) for pattern in target)
    elif kind == "fullmatch":
        passed = re.fullmatch(target, response.strip(), re.IGNORECASE | re.DOTALL) is not None
    elif kind == "json_equals":
        try:
            passed = json.dumps(json.loads(response), sort_keys=True, ensure_ascii=False) == json.dumps(target, sort_keys=True, ensure_ascii=False)
        except (ValueError, TypeError):
            passed = False
    elif kind == "max_words":
        passed = len(tokens(response)) <= target
    elif kind == "line_count":
        passed = len([line for line in response.splitlines() if line.strip()]) == target
    else:
        raise ValueError(f"Unknown rule: {kind}")
    return {"label": rule["label"], "dimension": rule["dimension"], "type": kind,
            "weight": rule.get("weight", 1), "passed": bool(passed)}


def evaluate_response(case, response):
    checks = [check_rule(response, r) for r in case["checks"]]
    weight = sum(r["weight"] for r in checks)
    rules = sum(r["weight"] for r in checks if r["passed"]) / weight
    nlp = lexical_scores(response, case["reference"])
    dimensions = {}
    for dimension in sorted({r["dimension"] for r in checks}):
        these = [r for r in checks if r["dimension"] == dimension]
        dimensions[dimension] = round(100 * sum(r["weight"] for r in these if r["passed"]) /
                                        sum(r["weight"] for r in these), 1)
    score = round(100 * (.75 * rules + .15 * nlp["f1"] + .10 * nlp["cosine"]), 1)
    return {"score": score, "rule_score": round(100 * rules, 1), "nlp": nlp,
            "dimensions": dimensions, "checks": checks, "word_count": len(tokens(response)),
            "failed_checks": sum(not r["passed"] for r in checks)}


def evaluate_pair(case, response_a=None, response_b=None):
    a = evaluate_response(case, case["response_a"] if response_a is None else response_a)
    b = evaluate_response(case, case["response_b"] if response_b is None else response_b)
    delta = round(a["score"] - b["score"], 1)
    return {"a": a, "b": b, "delta": delta,
            "preference": "tie" if abs(delta) < 2 else ("A" if delta > 0 else "B"),
            "evaluator": "Rules + lexical NLP v1"}


def benchmark(cases):
    results = []
    for c in cases:
        r = evaluate_pair(c)
        results.append({"id": c["id"], "category": c["category"], "expected": c["expected_preference"],
                        "predicted": r["preference"], "score_a": r["a"]["score"], "score_b": r["b"]["score"],
                        "match": r["preference"] == c["expected_preference"]})
    groups = {}
    for r in results:
        g = groups.setdefault(r["category"], {"total": 0, "correct": 0})
        g["total"] += 1
        g["correct"] += int(r["match"])
    return {"total": len(results), "correct": sum(r["match"] for r in results),
            "agreement": round(100 * sum(r["match"] for r in results) / max(1, len(results)), 1),
            "categories": groups, "results": results,
            "note": "Agreement on curated synthetic fixtures, not an independent model benchmark."}
