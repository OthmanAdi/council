"""Exercise the gate against real, disposable Git indexes and seat reports."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).resolve().parents[1] / "scripts" / "review_gate.py"


@unittest.skipUnless(shutil.which("git"), "requires Git")
class GateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "--quiet", "--template=")
        self.source = self.root / "example.txt"
        self.run_dir = self.root / "review"
        self.receipt = self.run_dir / "review-receipt.json"
        self.stage(b"a\n" * 50)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True)

    def stage(self, content):
        self.source.write_bytes(content)
        self.git("add", "example.txt")

    def report(self, round_no=1, findings="none", seat="Ayo", proof=""):
        path = self.run_dir / f"round{round_no}" / f"{seat}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"```council\nseat: {seat}\nround: {round_no}\nfindings: {findings}\n{proof}```\n",
            encoding="utf-8",
        )
        return path

    def gate(self, command, *args, status=0, cwd=None):
        p = subprocess.run(
            [sys.executable, "-B", str(GATE), command, str(self.run_dir), "--expect", "Ayo", *args],
            cwd=cwd or self.root, env=self.env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True,
        )
        self.assertEqual(p.returncode, status, p.stdout)
        self.assertNotIn("Traceback", p.stdout)
        return p.stdout

    def token(self):
        msg = self.gate("check", "--min-lines", "1", status=1)
        self.assertIn("Run Named Council", msg)
        return re.search("Staged review ID ([a-f0-9]{16})", msg).group(1)

    def sign(self, token, *args, status=0):
        return self.gate("sign", "--confirm-reviewed", token, *args, status=status)

    def test_signing_requires_explicit_review_and_ready_tally(self):
        token = self.token()
        self.assertFalse(self.run_dir.exists())
        self.gate("sign", status=2)
        self.sign(token, status=1)
        self.report(findings="AY-01=blocker, AY-02=should-fix")
        proof = "proof.AY-01: Keyboard activation now opens the editor on line 21.\n"
        self.report(2, "AY-01=fixed", proof=proof)
        self.sign(token, status=1)
        self.report(2, "AY-01=fixed, AY-02=better", proof=proof)
        self.sign(token, status=1)
        self.report(2, "AY-01=fixed, AY-02=fixed", proof=proof)
        self.sign(token, status=1)
        self.assertFalse(self.receipt.exists())
        proof += "proof.AY-02: Contrast ratio in the updated snapshot was 6.4 to 1.\n"
        self.report(2, "AY-01=fixed, AY-02=fixed", proof=proof)
        self.sign(token)
        self.gate("check")

    def test_staged_bytes_matter_even_when_line_counts_match(self):
        token = self.token()
        self.report()
        index = (self.root / ".git/index").read_bytes()
        self.sign(token)
        self.source.write_bytes(b"b\n" * 50)
        self.gate("check", cwd=self.run_dir)
        self.assertEqual(index, (self.root / ".git/index").read_bytes())
        self.git("add", "example.txt")
        self.assertIn("Stale receipt", self.gate("check", status=1))
        self.assertIn("ID mismatch", self.sign(token, status=1))
        self.stage(b"short\n")
        self.gate("check", status=1)  # Existing receipts never bypass on size.

    def test_changed_reports_and_roster_invalidate_receipt(self):
        token = self.token()
        path = self.report()
        self.sign(token, "--expect", "Bea", status=1)
        self.report(seat="Bea")
        self.sign(token, "--expect", "Bea")
        self.gate("check", "--expect", "Bea")
        self.gate("check", status=1)
        path.write_text("New prose.\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertIn("Stale receipt", self.gate("check", "--expect", "Bea", status=1))
        path.unlink()
        self.gate("check", "--expect", "Bea", status=1)

    def test_changed_evidence_invalidates_receipt(self):
        token = self.token()
        self.report()
        log = self.run_dir / "evidence" / "round2" / "check.log"
        log.parent.mkdir(parents=True)
        log.write_text("before")
        self.sign(token)
        self.gate("check")
        log.write_text("changed")
        self.assertIn("Stale receipt", self.gate("check", status=1))
        log.unlink()
        self.assertIn("Stale receipt", self.gate("check", status=1))

    def test_malformed_receipt_and_options_fail(self):
        token = self.token()
        self.report()
        self.sign(token)
        self.assertEqual(json.loads(self.receipt.read_text())["expected"], ["Ayo"])
        self.receipt.write_text("{", encoding="utf-8")
        self.gate("check", status=1)
        self.gate("check", "--min-lines", "0", status=2)
        self.gate("check", "--expect", "Ayo", status=2)

    def test_threshold_binary_mode_only_and_empty_index(self):
        self.gate("check", status=1)
        self.stage(b"line\n" * 49)
        self.gate("check")
        self.gate("check", "--min-lines", "49", status=1)
        self.stage(b"\x00\x01\x02")
        self.gate("check", status=1)
        self.stage(b"hello\n")
        self.git("-c", "user.name=Tester", "-c", "user.email=test@example.invalid",
                 "commit", "--quiet", "-m", "Seed fixture")
        self.gate("check")
        self.sign("old", status=1)
        self.git("update-index", "--chmod=+x", "example.txt")
        self.gate("check", status=1)


if __name__ == "__main__":
    unittest.main()
