import json
import unittest
from pathlib import Path
import subprocess
import sys

from checker import CONTRADICTED, OFF_TOPIC, PARTIAL, SUPPORTED, UNSUPPORTED, check_answer, find_missing_required, split_claims


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
POLICY = (EXAMPLES / "policy.txt").read_text(encoding="utf-8")


class CheckerTests(unittest.TestCase):
    def test_supported_example(self):
        answer = (EXAMPLES / "answer_supported.txt").read_text(encoding="utf-8")
        self.assertEqual([SUPPORTED, SUPPORTED, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_unsupported_example(self):
        answer = (EXAMPLES / "answer_unsupported.txt").read_text(encoding="utf-8")
        self.assertEqual([UNSUPPORTED, UNSUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_partial_example(self):
        answer = (EXAMPLES / "answer_partial.txt").read_text(encoding="utf-8")
        self.assertEqual([SUPPORTED, PARTIAL], [r.verdict for r in check_answer(POLICY, answer)])

    def test_changed_number_cannot_be_supported(self):
        result = check_answer(POLICY, "Customers may request a return within 30 days of delivery.")
        self.assertNotEqual(SUPPORTED, result[0].verdict)

    def test_equivalent_day_and_week_durations(self):
        answer = "Customers may request a return within two weeks of delivery."
        self.assertEqual(SUPPORTED, check_answer(POLICY, answer)[0].verdict)
        self.assertNotIn("Customers may request a return within 14 days of delivery.",
                         find_missing_required(POLICY, answer))
        self.assertEqual(SUPPORTED, check_answer("Returns are open for 7 days.",
                                                 "Returns are open for one week.")[0].verdict)
        self.assertEqual(SUPPORTED, check_answer("Returns are open for two weeks.",
                                                 "Returns are open for 14 days.")[0].verdict)

    def test_business_days_are_distinct_from_calendar_days(self):
        answer = "Approved refunds are issued within five days after inspection."
        self.assertNotEqual(SUPPORTED, check_answer(POLICY, answer)[0].verdict)
        answer = "Approved refunds are issued within five business days after inspection."
        self.assertEqual(SUPPORTED, check_answer(POLICY, answer)[0].verdict)
        self.assertNotEqual(SUPPORTED, check_answer(
            "Returns are open for 14 days.", "Returns are open for two business weeks.")[0].verdict)

    def test_empty_input(self):
        self.assertEqual([], check_answer(POLICY, "  \n  "))
        self.assertEqual(UNSUPPORTED, check_answer("  ", "Returns are allowed.")[0].verdict)

    def test_contradicts_example(self):
        answer = (EXAMPLES / "answer_contradicts.txt").read_text(encoding="utf-8")
        self.assertEqual([CONTRADICTED, CONTRADICTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_combined_supported_and_contradicted_claims(self):
        answer = (EXAMPLES / "answer_combined.txt").read_text(encoding="utf-8")
        results = check_answer(POLICY, answer)
        self.assertEqual([SUPPORTED, CONTRADICTED], [r.verdict for r in results])
        self.assertEqual("Returned items are not required to have original packaging.", results[1].claim)

    def test_negation_does_not_contradict_another_subject_or_added_detail(self):
        self.assertNotEqual(CONTRADICTED,
                            check_answer(POLICY, "Returned items are not damaged.")[0].verdict)
        self.assertNotEqual(CONTRADICTED,
                            check_answer(POLICY, "Approved refunds are not issued by a bank.")[0].verdict)
        self.assertEqual(CONTRADICTED,
                         check_answer(POLICY, "Digital gift cards are refundable.")[0].verdict)

    def test_pronoun_subject_does_not_hide_final_sale_conflict(self):
        self.assertEqual(CONTRADICTED,
                         check_answer(POLICY, "You can return final-sale items.")[0].verdict)
        self.assertEqual(SUPPORTED,
                         check_answer(POLICY, "You cannot return final-sale items.")[0].verdict)

    def test_permission_is_not_a_guarantee(self):
        claim = "Customers will request a return within 14 days of delivery."
        self.assertNotEqual(SUPPORTED, check_answer(POLICY, claim)[0].verdict)

    def test_after_window_contradicts_within_window(self):
        claim = "Customers may request a return after 14 days of delivery."
        result = check_answer(POLICY, claim)[0]
        self.assertEqual(CONTRADICTED, result.verdict)
        self.assertEqual("The closest policy sentence conflicts on the time window.", result.reason)

    def test_independent_clauses_and_semicolons(self):
        answer = ("Customers may request a return within two weeks of delivery "
                  "and approved refunds are issued within five business days after inspection.")
        self.assertEqual([SUPPORTED, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])
        answer = "Returned items must be unused; final-sale items cannot be returned."
        self.assertEqual([SUPPORTED, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_noun_phrase_is_not_split(self):
        self.assertEqual(1, len(split_claims("Returns and refunds are handled by email.")))

    def test_shared_must_be_condition_is_split(self):
        answer = "Returned items must be unused and in their original packaging."
        self.assertEqual([SUPPORTED, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_offtopic_example(self):
        answer = (EXAMPLES / "answer_offtopic.txt").read_text(encoding="utf-8")
        self.assertEqual([OFF_TOPIC, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_missing_required_facts(self):
        answer = (EXAMPLES / "answer_supported.txt").read_text(encoding="utf-8")
        self.assertEqual(["Final-sale items cannot be returned."], find_missing_required(POLICY, answer))
        self.assertIn("Customers may request a return within 14 days of delivery.",
                      find_missing_required(POLICY, "Customers may request a return after 14 days of delivery."))

    def test_demo_json(self):
        checker = EXAMPLES.parent / "checker.py"
        completed = subprocess.run(
            [sys.executable, str(checker), "--demo", "--json", "--missing"],
            capture_output=True, text=True, check=True,
        )
        cases = json.loads(completed.stdout)
        self.assertEqual(6, len(cases))
        supported = next(case for case in cases if case["name"] == "answer_supported.txt")
        self.assertEqual([SUPPORTED, SUPPORTED, SUPPORTED],
                         [claim["verdict"] for claim in supported["claims"]])
        self.assertEqual(["Final-sale items cannot be returned."], supported["missing_required"])


if __name__ == "__main__":
    unittest.main()
