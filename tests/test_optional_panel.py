"""Integration checks with synthetic data and mocked providers. No user files or credentials."""
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import council
import providers
import tally


def reply(text="Checked one claim.", items=None):
    return json.dumps(dict(observed=text, assumption="One source only.", findings=items or []))


def issue(text):
    return reply(items=[dict(evidence=text, severity="should-fix", action="Reproduce it.")])


class OptionalPanelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run_dir = self.root / "panel"
        self.img = self.root / "image.png"
        self.img.write_bytes((Path(__file__).resolve().parents[1] / "docs" / "council.png").read_bytes())
        self.chat = self.root / "chat.jsonl"
        self.chat.write_text('{"role":"user","content":"OLDER"}\n'
                             '{"role":"user","content":"Check this claim."}\n'
                             '{"role":"assistant","content":"Latest reply."}\n', encoding="utf-8")
        self.base = ["--model", "ollama:example", "--question", "Is it new?", "--kind", "idea"]
        self.mix = ["--host", "claude", "--mix", "--question", "Is it new?", "--kind", "idea"]

    def invoke(self, action, *argv):
        self.log = io.StringIO()
        with redirect_stdout(self.log), redirect_stderr(self.log):
            return council.main([action, str(self.run_dir), *argv, "--jobs", "1"])

    def state(self):
        return council.load_state(self.run_dir)

    @patch("providers.ask", return_value=reply())
    @patch("cli_clients.available", return_value=True)
    def test_explicit_mixing_and_image_follows_same_approved_seats(self, available, ask):
        args = self.mix + ["--image", str(self.img), "--chat", str(self.chat), "--turns", "1"]
        self.assertEqual(self.invoke("run", *args), 0)
        self.assertFalse(self.run_dir.exists())
        self.assertIn("codex:default", self.log.getvalue())
        ask.assert_not_called()
        self.assertEqual(self.invoke("run", *args, "--execute"), 0)
        self.assertEqual([x.args[0] for x in ask.call_args_list], ["claude-cli", "codex", "claude-cli"])
        for x in ask.call_args_list:
            self.assertEqual(x.kwargs["images"], (("image/png", self.img.read_bytes()),))
            self.assertIn("Latest reply.", x.args[2])
            self.assertNotIn("OLDER", x.args[2])
            self.assertIn("originality", x.args[2])
        self.assertEqual(self.invoke("followup", "--seat", "Jo", "--execute"), 2)
        self.assertEqual(ask.call_count, 3)

    @patch("providers.ask", return_value=reply())
    @patch("cli_clients.available", side_effect=lambda p: p == "codex")
    def test_guest_missing_never_sends_outside_current_host(self, available, ask):
        self.assertEqual(self.invoke("run", "--host", "codex", "--mix", "--question", "Q", "--execute"), 0)
        self.assertIn("unavailable", self.state()["fallback"])
        self.assertEqual([x.args[0] for x in ask.call_args_list], ["codex"]*3)
        self.assertIn("unavailable", council.read(self.run_dir / "index.html"))

    @patch("cli_clients.available", return_value=True)
    def test_no_mix_means_no_other_login_probe(self, available):
        self.assertEqual(self.invoke("run", "--host", "claude", "--question", "One"), 0)
        available.assert_called_once_with("claude-cli")

    @patch("providers.ask")
    def test_changed_evidence_rejected_before_launch(self, ask):
        f = self.root / "brief.md"
        f.write_text("Old.", encoding="utf-8")
        args = self.base + ["--file", str(f)]
        self.assertEqual(self.invoke("run", *args), 0)
        pin = re.search("Input fingerprint ([0-9a-f]{64})", self.log.getvalue()).group(1)
        f.write_text("Different.", encoding="utf-8")
        self.assertEqual(self.invoke("run", *args, "--execute", "--expect-inputs", pin), 2)
        ask.assert_not_called()
        self.assertFalse(self.run_dir.exists())

    @patch("providers.ask")
    def test_blind_then_probe_then_debate_then_recheck(self, ask):
        ask.side_effect = [issue("First witness"), reply("Second witness"), reply("Third witness"),
                           "Point A", "Point B", "Point C", "Rebuttal A", "Rebuttal B", "Rebuttal C",
                           "Decision based on a test.", reply(items=[dict(id="S1-01", status="fixed",
                                                                         evidence="It now returns 1.")])]
        self.assertEqual(self.invoke("run", *self.base, "--image", str(self.img), "--probe", "--debate", "--execute"), 1)
        prompts = [c.args[2] for c in ask.call_args_list]
        self.assertEqual(len(prompts), 10)
        self.assertTrue(all(c.kwargs["images"] == (("image/png", self.img.read_bytes()),)
                            for c in ask.call_args_list))
        self.assertNotIn("First witness", prompts[1])
        self.assertIn("First witness", prompts[3])
        self.assertNotIn("Second witness", prompts[3])
        self.assertIn("Second witness", prompts[6])
        self.assertIn("Point B", prompts[6])
        self.assertNotIn("Rebuttal A", prompts[7])
        self.assertIn("Rebuttal A", prompts[9])
        self.assertIn("Rebuttal C", prompts[9])
        self.assertNotIn("seat: Jo", prompts[6])
        self.assertFalse(tally.build(self.run_dir)["ready"])
        self.assertEqual([d["mode"] for d in self.state()["discussions"]], ["probe", "debate"])
        self.assertIn("Debate and synthesis", council.read(self.run_dir / "index.html"))
        self.assertEqual(self.invoke("recheck", "--question", "New observations", "--execute"), 0)
        self.assertNotIn("Rebuttal", ask.call_args.args[2])
        self.assertEqual(ask.call_args.kwargs["images"], ())
        self.assertNotIn("Second witness", ask.call_args.args[2])
        self.assertTrue(tally.build(self.run_dir)["ready"])
        self.assertEqual(self.invoke("debate", "--execute"), 2)

    @patch("providers.ask")
    def test_incomplete_blind_round_cannot_start_debate(self, ask):
        ask.side_effect = [reply(), "malformed", reply()]
        self.assertEqual(self.invoke("run", *self.base, "--debate", "--execute"), 2)
        self.assertEqual(self.invoke("debate", "--execute"), 2)
        self.assertFalse((self.run_dir / "discussions").exists())
        self.assertEqual(ask.call_count, 3)

    @patch("providers.ask")
    def test_interrupted_debate_retries_only_missing_responses(self, ask):
        ask.side_effect = [reply(), reply(), reply(), "One", providers.ProviderError("offline"), "Three",
                           "Two", "Chair"]
        self.assertEqual(self.invoke("run", *self.base, "--execute"), 0)
        self.assertEqual(self.invoke("debate", "--execute"), 2)
        self.assertEqual(self.state()["discussions"][0]["status"], "failed")
        self.assertEqual(self.invoke("debate", "--execute"), 0)
        self.assertEqual(ask.call_count, 8)
        self.assertEqual(self.invoke("debate", "--execute"), 0)
        self.assertEqual(ask.call_count, 8)

    @patch("providers.ask")
    def test_followup_bound_to_recipient_and_explicit_thread(self, ask):
        ask.side_effect = [reply("Mira only"), reply("Jo only"), reply("Dev only"), "Answer B", "Continued"]
        self.assertEqual(self.invoke("run", *self.base, "--execute"), 0)
        f = self.root / "windows.txt"
        f.write_bytes(b"Extra file\r\nTwo lines\r\n")
        self.assertEqual(self.invoke("followup", "--seat", "Jo", "--file", str(f),
                                     "--question", "What changed?", "--execute"), 0)
        prompt = ask.call_args.args[2]
        self.assertIn("Jo only", prompt)
        self.assertNotIn("Mira only", prompt)
        self.assertIn("Extra file", prompt)
        thread = self.state()["discussions"][-1]["id"]
        follow = ["--after", thread, "--question", "Explain.", "--execute"]
        self.assertEqual(self.invoke("followup", "--seat", "Dev", *follow), 2)
        self.assertEqual(self.invoke("followup", "--seat", "Jo", *follow), 0)
        self.assertIn("Answer B", ask.call_args.args[2])
        self.assertIn("What changed?", ask.call_args.args[2])
        self.assertEqual(ask.call_count, 5)

    @patch("providers.ask", return_value=reply())
    def test_resume_rejects_replaced_screenshot(self, ask):
        self.assertEqual(self.invoke("run", *self.base, "--image", str(self.img), "--execute"), 0)
        photo = self.run_dir / "evidence" / "round1" / "image-1.png"
        original = photo.read_bytes()
        photo.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        self.assertEqual(self.invoke("resume", "--execute"), 2)
        self.assertEqual(self.invoke("debate", "--execute"), 2)
        self.assertEqual(ask.call_count, 3)

    @patch("providers.ask", return_value=reply())
    def test_frozen_background_input_survives_source_change(self, ask):
        with patch("background.launch", return_value="1"*16) as launch:
            self.assertEqual(self.invoke("run", *self.base, "--image", str(self.img), "--background",
                                         "--execute"), 0)
        ask.assert_not_called()
        original = self.img.read_bytes()
        self.img.write_bytes(b"replaced")
        payload = json.loads(json.dumps(launch.call_args.args[1]))
        with patch("background.cancelled", return_value=False), redirect_stdout(io.StringIO()):
            self.assertEqual(council.run_background(payload, "1"*16), 0)
        self.assertEqual(ask.call_args.kwargs["images"][0][1], original)
        self.assertTrue((self.run_dir / "results" / ("1"*16 + ".txt")).is_file())

    @patch("providers.ask", return_value=reply())
    def test_stdin_includes_only_selected_turns(self, ask):
        stdin = io.TextIOWrapper(io.BytesIO(self.chat.read_bytes()))
        with patch("sys.stdin", stdin):
            self.assertEqual(self.invoke("run", *self.base, "--chat", "-", "--turns", "1", "--execute"), 0)
        self.assertIn("Latest reply.", ask.call_args.args[2])
        self.assertNotIn("OLDER", ask.call_args.args[2])
