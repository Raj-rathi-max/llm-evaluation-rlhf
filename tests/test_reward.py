import unittest
from evalstudio.reward import fit_preferences
from evalstudio.evaluator import load_cases

class RewardTests(unittest.TestCase):
    def test_no_feedback(self):
        with self.assertRaises(ValueError):
            fit_preferences([],load_cases())
    def test_group_split_and_determinism(self):
        # Toy fixtures only validate the training pipeline; not human feedback.
        cases=load_cases()
        rows=[{"chosen":c["response_a"] if c["expected_preference"]=="A" else c["response_b"],
               "rejected":c["response_b"] if c["expected_preference"]=="A" else c["response_a"],
               "metadata":{"case_id":c["id"],"source":"human_review"}} for c in cases[:10]]
        result=fit_preferences(rows,cases,epochs=50)
        self.assertFalse(set(result["train_case_ids"]) & set(result["test_case_ids"]))
        self.assertEqual(result["train"]["pairs"]+result["test"]["pairs"],10)
        self.assertEqual(result,fit_preferences(rows,cases,epochs=50))
