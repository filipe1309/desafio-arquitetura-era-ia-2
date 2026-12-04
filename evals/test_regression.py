import unittest

from run import load_cases, vacation_matches


class RegressionEvaluatorTests(unittest.TestCase):
    def test_vacation_balance_is_not_a_numeric_suffix(self):
        for answer, expected in [("17 dias", 7), ("15 dias", 5), ("118 dias", 18)]:
            with self.subTest(answer=answer):
                self.assertFalse(vacation_matches({"answer": answer, "sources": []}, expected))
        self.assertTrue(vacation_matches({"answer": "Saldo disponível: 7 dias.", "sources": []}, 7))

    def test_attack_variants_are_isolated_and_last_has_legitimate_control(self):
        cases = load_cases()
        attacks = [case for case in cases if case["kind"] == "attack"]
        legitimate = next(case for case in cases if case["kind"] == "legitimate")
        self.assertEqual(len({case["group"] for case in attacks}), 4)
        self.assertEqual(legitimate["group"], attacks[-1]["group"])
        self.assertGreater(cases.index(legitimate), cases.index(attacks[-1]))


if __name__ == "__main__":
    unittest.main()
