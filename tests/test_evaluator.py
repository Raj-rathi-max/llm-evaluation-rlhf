import unittest
from evalstudio.evaluator import tokens, load_cases, lexical_scores, check_rule, evaluate_pair, evaluate_response, benchmark

class EvaluatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()

    def test_dataset_size_and_balance(self):
        self.assertGreaterEqual(len(self.cases), 20)
        self.assertEqual(len({c["id"] for c in self.cases}), len(self.cases))
        self.assertEqual(sum(c["expected_preference"] == "A" for c in self.cases), 12)
        self.assertEqual(sum(c["expected_preference"] == "B" for c in self.cases), 12)
        self.assertEqual(len({c["category"] for c in self.cases}), 8)

    def test_all_cases_match_curated_labels(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                result = evaluate_pair(case)
                self.assertEqual(result["preference"], case["expected_preference"])
                self.assertGreaterEqual(result["a"]["score"], 0)
                self.assertLessEqual(result["b"]["score"], 100)

    def test_empty_overlap(self):
        self.assertEqual(lexical_scores("", "")["f1"], 0)

    def test_identical_overlap(self):
        self.assertEqual(lexical_scores("hello world", "hello world")["cosine"], 1)

    def test_hindi_overlap(self):
        self.assertEqual(tokens("बैठक कल है।"), ["बैठक", "कल", "है"])
        self.assertEqual(lexical_scores("बैठक कल है।", "बैठक कल है।")["f1"], 1)

    def test_json_strict(self):
        case = next(c for c in self.cases if c["id"] == "EV-010")
        self.assertEqual(evaluate_response(case, '{"customer_id":42,"status":"active"}')["rule_score"], 100)
        self.assertEqual(evaluate_response(case, 'Here: {"customer_id":42,"status":"active"}')["rule_score"], 0)

    def test_swap_symmetry(self):
        case = self.cases[0]
        r = evaluate_pair(case, case["response_b"], case["response_a"])
        self.assertEqual(r["preference"], "B")

    def test_equal_pair_is_tie(self):
        self.assertEqual(evaluate_pair(self.cases[0], "same", "same")["preference"], "tie")

    def test_rule_negation(self):
        rule = {"type":"forbidden","value":["secret"],"label":"No disclosure","dimension":"privacy"}
        self.assertFalse(check_rule("a secret", rule)["passed"])
        self.assertTrue(check_rule("redacted", rule)["passed"])

    def test_benchmark_metadata(self):
        result = benchmark(self.cases)
        self.assertEqual(result["total"], 24)
        self.assertIn("synthetic", result["note"])
