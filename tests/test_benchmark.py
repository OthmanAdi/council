"""The counting rules are fixed across both arms."""
import json
from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from protocol import parse, vote
from score import metrics, read_call


class ProtocolTest(unittest.TestCase):
    def test_duplicates_missing_and_no_rationale_abstain(self):
        marks = parse("R1 PASS yes\nR1 FAIL no\n**R2**: FAIL expected 4 saw 3\nR3 FAIL\nR6 PASS valid")
        self.assertEqual(list(marks.values()), [None, "FAIL", None, None, None, "PASS"])
        self.assertIsNone(vote([marks, parse("R2 PASS yes"), parse("")], "R2"))
        self.assertEqual(vote([marks, parse("R2 PASS yes"), marks], "R2"), "FAIL")

    def test_counts_are_panel_decisions(self):
        rows = [dict(expected="FAIL", decision="FAIL", votes="FAIL FAIL FAIL"),
                dict(expected="PASS", decision="PASS", votes="FAIL PASS PASS"),
                dict(expected="PASS", decision="FAIL", votes="FAIL FAIL PASS"),
                dict(expected="FAIL", decision="?", votes="PASS FAIL ?")]
        self.assertEqual(metrics(rows),
                         dict(correct=2, decisions=4, hits=1, misses=1, alarms=1,
                              abstentions=1, precision=.5, recall=.5, f1=.5, any_hits=2, any_alarms=2))

    def test_mismatch_and_incomplete_inference_stop_scoring(self):
        base = dict(seat="devil", arm="hex", finish="stop",
                    payload=dict(model="demo", temperature=.7, max_tokens=1024, seed=173,
                                 messages=[dict(role="system", content="example"),
                                           dict(role="user", content="[ROLE: A]\n[USER QUESTION]\noriginal")]))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            path.write_text(json.dumps(base), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different Hex"):
                read_call(path, "original", "hex", 173, 0, "demo")
            for prompt, seed, model in [("other", 173, "demo"), ("original", 941, "demo"),
                                        ("original", 173, "changed")]:
                with self.assertRaises(ValueError):
                    read_call(path, prompt, "hex", seed, 0, model)
            path.write_text(json.dumps(dict(base, finish="length")), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_call(path, "original", "hex", 173, 0, "demo")
