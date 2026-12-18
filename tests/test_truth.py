"""Check the frozen benchmark contract without running either council."""

import re
import unittest

from benchmarks import truth


class FixtureTests(unittest.TestCase):
    def test_only_review_inputs(self):
        self.assertEqual({p.stem for p in truth.PROJECTS.glob("*.py")}, set(truth.evaluate()))
        for path in truth.PROJECTS.glob("*.py"):
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                self.assertLessEqual(len(source), 2300)
                self.assertEqual(re.findall(r"^R([1-6]) ", source, re.M), list("123456"))

    def test_executed_answers(self):
        expected = {
            "dispatch": {"R2", "R5"},
            "legacy": {"R4", "R5"},
            "printshop": {"R2", "R4", "R5"},
            "readings": {"R3"},
            "rooms": set(),
        }
        data = truth.evaluate()
        self.assertEqual(data.keys(), expected.keys())
        self.assertEqual(data, truth.evaluate())
        for name, requirements in data.items():
            with self.subTest(name=name):
                self.assertEqual(set(requirements), {f"R{i}" for i in range(1, 7)})
                self.assertEqual({r for r, ok in requirements.items() if not ok}, expected[name])


if __name__ == "__main__":
    unittest.main()
