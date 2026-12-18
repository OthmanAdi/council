"""Verify the historical comparison without contacting a model or executing upstream code."""
import importlib.util
import pathlib
import unittest

FIELD = pathlib.Path(__file__).resolve().parents[1] / "benchmarks" / "field"
spec = importlib.util.spec_from_file_location("field_score", FIELD / "score.py")
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)


class FieldTests(unittest.TestCase):
    def setUp(self):
        self.rows = score.read(FIELD / "evidence.json")

    def test_published_results_match_adjudications(self):
        self.assertEqual(len(self.rows), 96)
        self.assertEqual(score.report(self.rows), (FIELD / "RESULTS.md").read_text(encoding="utf-8"))
        hits, groups = score.tally(self.rows)
        self.assertEqual(sum(map(len, groups.values())), 12)
        self.assertEqual(len(hits["tools", "codex", "council"]), 9)
        difference = hits["tools", "claude", "hex"] ^ hits["tools", "claude", "council"]
        self.assertEqual(difference, {"J2"})

    def test_missing_duplicate_unexplained_or_wrong_project_fails(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]],
                     [dict(self.rows[0], matched={"invalid": "wrong"})] + self.rows[1:],
                     [dict(self.rows[0], matched={"A1": ""})] + self.rows[1:]):
            with self.assertRaises(ValueError):
                score.tally(rows)

    def test_two_projects_in_an_answer_share_a_fingerprint(self):
        paired = next(r for r in self.rows if r["mode"] == "tools")
        paired["answer_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "paired report"):
            score.tally(self.rows)

    def test_each_recorded_regression_changed_at_the_fix(self):
        results = score.read(FIELD / "oracle/results.json")
        for project in score.PROJECTS:
            meta = score.read(FIELD / "oracle" / project / "meta.json")
            for bug in meta["bugs"]:
                observed = results[bug["id"]]
                self.assertNotEqual(observed["before"], observed["after"])
                self.assertNotEqual(results["sha256"][project], results["sha256"][bug["id"]])
