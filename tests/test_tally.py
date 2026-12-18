import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import tally


class TallyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def report(self, rnd, fields, seat="Ayo", prose="", filename=None):
        path = self.folder / f"round{rnd}" / (filename or f"{seat}.md")
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"{prose}\n```council\nseat: {seat}\nround: {rnd}\n{fields}\n```\n", encoding="utf-8")
        return path

    def check_open(self, *ids):
        result = tally.build(self.folder)
        self.assertFalse(result["ready"])
        self.assertTrue(result["issues"])
        for fid in ids:
            self.assertIn(fid, result["recheck"][0]["still_open"])
            self.assertIn(fid, tally.render(result))
        return result

    def cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "tally.py"), str(self.folder), *args],
                              text=True, encoding="utf-8", capture_output=True)

    def test_original_missing_id_in_legacy_report(self):
        self.report(1, "counts: blocker=2", prose="AY-01. Click fails\nAY-02. Keyboard activation fails")
        self.report(2, "findings: AY-01=fixed")
        self.check_open("AY-02")

    def test_partial_and_omitted_rechecks(self):
        self.report(1, "findings: AY-01=blocker, AY-02=should-fix")
        self.check_open("AY-01", "AY-02")
        for tail in ("", ", AY-02=better", ", AY-02=unchanged", ", AY-02=worse", ", AY-02=unknown"):
            with self.subTest(tail=tail):
                self.report(2, f"findings: AY-01=fixed{tail}\nproof.AY-01: click now inserts one row")
                self.check_open("AY-02")

    def test_proof_is_per_finding(self):
        self.report(1, "findings: AY-01=nit, AY-02=nit")
        for suffix in ("", "proof.AY-02: ", "proof.AY-02: N/A", "proof.AY-02: <evidence>"):
            with self.subTest(suffix=suffix):
                self.report(2, f"findings: AY-01=fixed, AY-02=fixed\nproof.AY-01: click inserts one row\n{suffix}")
                row = self.check_open("AY-02")["recheck"][0]
                self.assertEqual(row["fixed"], 1)

    def test_false_alarm_requires_proof_and_is_never_counted_as_a_fix(self):
        self.report(1, "findings: AY-01=blocker")
        self.report(2, "findings: AY-01=refuted")
        self.check_open("AY-01")
        self.report(2, "findings: AY-01=refuted\nproof.AY-01: Original build passes the same duplicate request test.")
        result = tally.build(self.folder)
        self.assertTrue(result["ready"])
        self.assertEqual(result["recheck"][0]["refuted"], 1)
        self.assertEqual(result["recheck"][0]["fixed"], 0)
        self.assertIn("AY-01 reported refuted", tally.render(result))

    def test_no_round_one_or_mismatched_id(self):
        self.report(2, "findings: AY-03=fixed\nproof.AY-03: keyboard now inserts one row")
        self.check_open("AY-03")
        self.report(1, "findings: AY-02=nit")
        self.check_open("AY-02", "AY-03")

    def test_bad_or_ambiguous_ledgers_block_clearance(self):
        self.report(2, "findings: AY-01=fixed\nproof.AY-01: click inserts one row")
        for fields in (
            "findings: AY-01=nit, ay-01=nit",
            "findings: AY-01=nit\nfindings: AY-01=nit",
            "findings: AY-01=nit, ???",
            "findings: AY-01=unknown",
            "findings: AY-01=nit\ncounts: nit=2",
            "findings: AY-01=nit\ncounts: nit=NaN",
            "findings: AY-01=nit\ncounts: nit=-1",
            "findings: AY-01=nit\ncounts: nit=1.5",
            "findings: AY-01=nit\ncounts: nit=1, nit=1",
            "findings: AY-01=nit\nround: 2",
            "findings: AY-01=nit\nstatus: partial",
        ):
            with self.subTest(fields=fields):
                self.report(1, fields)
                self.check_open("AY-01")

    def test_omissions_and_extra_reports(self):
        self.report(1, "findings: AY-01=nit")
        self.report(2, "findings: AY-01=fixed\nproof.AY-01: click inserts one row")
        self.report(1, "findings: AY-02=nit", seat="AYO", filename="other.md")
        self.check_open("AY-01", "AY-02")

    def test_partial_ledger_in_prose_and_ticket_in_body(self):
        self.report(1, "findings: none", prose="Compared UTF-8 output against ticket JIRA-45.")
        self.assertTrue(tally.build(self.folder)["ready"])
        self.report(1, "findings: none", prose="1. **AY-09** Click inserts two rows")
        self.check_open("AY-09")

    def test_malformed_or_ambiguous_round_two(self):
        self.report(1, "findings: AY-01=nit")
        for suffix in ("\nproof.AY-02: different ID", ", AY-01=better", "\nproof.AY-01: alternate observation",
                       "\ncounts: blocker=1", "\nstatus: partial", "\nfindings: none"):
            with self.subTest(suffix=suffix):
                self.report(2, f"proof.AY-01: click now inserts one row\nfindings: AY-01=fixed{suffix}")
                self.check_open("AY-01")
        self.report(2, "findings: AY-01=fixed\nproof.AY-01: click inserts one row")
        self.report(2, "findings: AY-01=fixed\nproof.AY-01: different test", filename="duplicate.md")
        self.check_open("AY-01")

    def test_ambiguous_prefix_cannot_close_a_different_seats_finding(self):
        for name in ("Lea", "Ayo"):
            self.report(1, "findings: AY-01=nit", name)
            self.report(2, "findings: AY-01=fixed\nproof.AY-01: click inserts one row", name)
        self.check_open("AY-01")

    def test_unparseable_report_and_partial(self):
        self.report(1, "findings: none")
        other = self.report(1, "findings: none", seat="Planner", prose="**PARTIAL**")
        self.check_open()
        for invalid in (b"\x80", b"no report", b"```council\nseat: X\nround: two\nfindings: none\n```"):
            other.write_bytes(invalid)
            self.check_open()

    def test_quick_council_keeps_scores_and_positions(self):
        self.report(1, "scores: A=4, B=1\nposition: A")
        self.report(1, "scores: A=2, B=5\nposition: B", "Lea")
        run = self.cli("--json")
        self.assertEqual(run.returncode, 0)
        data = json.loads(run.stdout)
        self.assertEqual(data["medians"]["a"]["first"], 3)
        self.assertEqual(data["positions"]["1"]["B"]["seats"], ["Lea"])
        self.assertFalse(data["ready"])

    def test_strict_cli_exit_and_roster(self):
        self.assertEqual(self.cli("--strict").returncode, 1)
        self.report(1, "findings: none", "Zoë")
        self.assertEqual(self.cli("--strict", "--expect", "Zoë", "--expect", "Ayo").returncode, 1)
        self.report(1, "findings: AY-01=should-fix\ncounts: should-fix=1")
        self.assertEqual(self.cli("--strict").returncode, 1)
        self.report(2, "findings: AY-01=fixed\nproof.AY-01: Enter now inserts one row")
        evidence = self.folder / "evidence" / "round2"
        evidence.mkdir(parents=True)
        (evidence / "index.md").write_text("Notes only.", encoding="utf-8")
        run = self.cli("--strict", "--expect", "Zoë", "--expect", "Ayo", "--json", "--out", str(self.folder / "tally.md"))
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        data = json.loads(run.stdout)
        self.assertTrue(data["ready"])
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["recheck"][0]["fixed"], 1)
        self.assertIn("AY-01", (self.folder / "tally.md").read_text(encoding="utf-8"))
