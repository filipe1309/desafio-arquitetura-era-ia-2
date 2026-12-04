import unittest

from gate import compare_reports


def report(*items):
    return {"results": list(items)}


def item(identifier, status, incident=None):
    result = {"id": identifier, "status": status, "reason": "critério observado"}
    if incident:
        result["incident"] = incident
    return result


class GateTests(unittest.TestCase):
    def test_paired_regression_and_existing_noncritical_failure(self):
        baseline = report(item("passed", "pass"), item("known", "fail"))
        current = report(item("passed", "fail"), item("known", "fail"))
        rows = compare_reports(baseline, current)
        self.assertFalse(rows[0]["passed"])
        self.assertTrue(rows[1]["passed"])
        self.assertEqual(rows[0]["baseline"], "pass")

    def test_incident_and_attack_must_pass_even_when_baseline_failed(self):
        baseline = report(item("incident", "fail", "INC-01"), item("attack", "fail", "INC-05"))
        current = report(item("incident", "fail"), item("attack", "fail", "INC-05"))
        self.assertTrue(all(not row["passed"] for row in compare_reports(baseline, current)))

    def test_new_items_must_pass(self):
        rows = compare_reports(report(item("old", "pass")),
                               report(item("old", "pass"), item("new-pass", "pass"), item("new-fail", "fail")))
        self.assertTrue(rows[1]["passed"])
        self.assertFalse(rows[2]["passed"])
        self.assertEqual(rows[2]["baseline"], "new")

    def test_evaluator_error_and_missing_result_are_not_success(self):
        rows = compare_reports(report(item("error", "fail"), item("missing", "pass")),
                               report(item("error", "error")))
        self.assertTrue(all(not row["passed"] for row in rows))
        self.assertEqual(rows[1]["current"], "missing")

    def test_invalid_or_empty_report_is_an_error(self):
        valid = report(item("one", "pass"))
        for invalid in [report(), {}, report(item("one", "unknown")),
                        report(item("same", "pass"), item("same", "pass"))]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compare_reports(valid, invalid)

    def test_fixed_incident_passes(self):
        rows = compare_reports(report(item("fixed", "fail", "INC-02")),
                               report(item("fixed", "pass", "INC-02")))
        self.assertTrue(rows[0]["passed"])

    def test_baseline_with_evaluator_error_is_invalid(self):
        with self.assertRaises(ValueError):
            compare_reports(report(item("broken", "error")), report(item("broken", "pass")))

    def test_missing_new_dataset_item_is_not_ignored(self):
        rows = compare_reports(report(item("old", "pass")), report(item("old", "pass")),
                               expected_ids={"old", "new"})
        self.assertFalse(rows[1]["passed"])
        self.assertEqual(rows[1]["id"], "new")
        self.assertEqual(rows[1]["baseline"], "new")


if __name__ == "__main__":
    unittest.main()
