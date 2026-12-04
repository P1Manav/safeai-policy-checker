import json
import unittest
from pathlib import Path
import subprocess
import sys

from checker import CONTRADICTED, OFF_TOPIC, PARTIAL, SUPPORTED, UNSUPPORTED, check_answer, find_missing_required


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

    def test_empty_input(self):
        self.assertEqual([], check_answer(POLICY, "  \n  "))
        self.assertEqual(UNSUPPORTED, check_answer("  ", "Returns are allowed.")[0].verdict)

    def test_contradicts_example(self):
        answer = (EXAMPLES / "answer_contradicts.txt").read_text(encoding="utf-8")
        self.assertEqual([CONTRADICTED, CONTRADICTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_offtopic_example(self):
        answer = (EXAMPLES / "answer_offtopic.txt").read_text(encoding="utf-8")
        self.assertEqual([OFF_TOPIC, SUPPORTED], [r.verdict for r in check_answer(POLICY, answer)])

    def test_missing_required_facts(self):
        answer = (EXAMPLES / "answer_supported.txt").read_text(encoding="utf-8")
        self.assertEqual(["Final-sale items cannot be returned."], find_missing_required(POLICY, answer))

    def test_demo_json(self):
        checker = EXAMPLES.parent / "checker.py"
        completed = subprocess.run(
            [sys.executable, str(checker), "--demo", "--json", "--missing"],
            capture_output=True, text=True, check=True,
        )
        cases = json.loads(completed.stdout)
        self.assertEqual(5, len(cases))
        supported = next(case for case in cases if case["name"] == "answer_supported.txt")
        self.assertEqual([SUPPORTED, SUPPORTED, SUPPORTED],
                         [claim["verdict"] for claim in supported["claims"]])
        self.assertEqual(["Final-sale items cannot be returned."], supported["missing_required"])


if __name__ == "__main__":
    unittest.main()
