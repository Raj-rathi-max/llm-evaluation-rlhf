# Architecture

```mermaid
flowchart LR
  U[Human reviewer] --> W[Responsive web dashboard]
  W --> API[FastAPI]
  D[24 synthetic labeled cases] --> API
  API --> E[Rule checks + lexical NLP]
  API --> J[Optional API judge]
  J --> L[Configured LLM provider]
  API --> S[(SQLite audit store)]
  S --> X[Human preference JSONL]
  X --> R[Pairwise reward baseline]
  E --> B[Benchmark report]
```

## Data flow

1. The dashboard loads a reference-labeled case and two candidate responses. Candidates can be edited without modifying source fixtures.
2. Deterministic rules check reference evidence and explicit constraints. Token overlap and term-frequency cosine provide lexical signals.
3. The optional judge sends only the current case prompt, reference and responses after an explicit user click. It uses a server-side key and validates the returned JSON rubric.
4. Human reviewers choose A, B, tie or skip, optionally in blind mode (reference and automated score hidden; candidate order randomized). Their review stores the **actual displayed candidate text**, confidence, notes, timestamp and scores.
5. The audit export retains all choices. The preference export includes only A/B choices as prompt/chosen/rejected records with case ID and review metadata.
6. A CLI can fit a small linear pairwise reward model from collected human preferences. It separates cases between train and test to reduce leakage. No actual LLM policy is updated.

## Evaluation scoring

`score = 100 × (0.75 × weighted-rule-pass-rate + 0.15 × token-F1 + 0.10 × cosine)`

- Required evidence: one or more regular-expression alternatives.
- Forbidden evidence: no forbidden pattern may match.
- Format: full regular-expression match, exact JSON, maximum token count or nonempty line count.
- NLP: Unicode-aware token counts, multiset overlap precision/recall/F1 and term-frequency cosine.
- Pairwise preference: A or B for a score difference of at least 2 points; otherwise tie.
- Per-dimension scores only reflect checks actually defined for the case; there is no fabricated universal correctness score.

## Threat model and limitations

Local single-reviewer research demo; no authentication, multi-user isolation, or production rate limits. Run on localhost and avoid real confidential/PII-containing data. Browser output uses text nodes, and SQL statements bind user values. LLM prompt-injection defenses are best effort, not guarantees. Do not expose this server directly to the internet. No secret keys are sent to the browser. The external API may charge and retain data under its policies. Curated checks can be gamed and lexical overlap can penalize valid paraphrases; an independent benchmark is needed to claim generalization. Reference rules are not external factual verification.
