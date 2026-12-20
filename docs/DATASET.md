# Dataset card — Synthetic QA v1

**24 hand-authored evaluation fixtures**, created for this portfolio application. No private client or employer data, no actual production model transcripts. Candidate responses and labels are synthetic examples, not observed GPT/Claude/Gemini outputs.

Eight categories, three cases each: factual accuracy, reasoning, groundedness, structured output, coding, safety and privacy, multilingual, summarization. Preferred position is balanced (12 A, 12 B).

Each record includes ID, title, category, difficulty, prompt, reference answer, two candidate responses, weighted checks, expected preference and reference rationale.

## Intended use

Regression tests, evaluator demonstration, human-review interface exercises, and understanding how rule-based evaluation compares with lexical measures. Collect actual human judgments separately for preference learning.

## Limitations

Small, deliberately clean and constructed together with the evaluator. It is **not** held-out, independently sampled, representative of all language tasks, or a benchmark of a named model. Most examples are short and the labels are deliberately unambiguous. A match to the synthetic label is not proof of real-world factual accuracy or safety. The benchmark report records results without fabricating human feedback.
