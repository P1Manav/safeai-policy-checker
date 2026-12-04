import unittest
from pathlib import Path

from checker import PARTIAL, SUPPORTED, UNSUPPORTED, check_answer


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


if __name__ == "__main__":
    unittest.main()
