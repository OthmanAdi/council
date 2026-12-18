import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from coverage_check import compare


class ContractTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.scope = self.folder / "scope.tsv"
        self.scope.write_text("queue\tR1\nqueue\tR2\n")
        self.roster = {name: self.folder / name for name in ("Min", "Ray", "Sol")}

    def test_unanimity_then_single_counterexample_and_missing_check(self):
        for path in self.roster.values():
            path.write_text("queue\tR1\tPASS\ta, b ordered\nqueue\tR2\tPASS\tgot a\n")
        self.assertTrue(compare(self.scope, self.roster)["covered"])
        self.roster["Ray"].write_text("queue\tR1\tFAIL\tb, a sorted by ID\n")
        result = compare(self.scope, self.roster)
        self.assertFalse(result["covered"])
        self.assertEqual([r["status"] for r in result["checks"]], ["DISPUTED", "GAP"])
        self.assertEqual(result["checks"][1]["evidence"]["Ray"][0], "MISSING")

    def test_duplicate_unexplained_unknown_and_incomplete_rows(self):
        path = self.roster["Sol"]
        for invalid in ("queue\tR1\tPASS\t", "queue\tR9\tFAIL\tprobe",
                        "queue\tR1\tPASS\tx\nqueue\tR1\tFAIL\ty"):
            path.write_text(invalid)
            with self.assertRaises(ValueError):
                compare(self.scope, self.roster)
        path.write_text("queue\tR1\tUNKNOWN\tmissing input\n")
        self.assertFalse(compare(self.scope, self.roster)["covered"])
