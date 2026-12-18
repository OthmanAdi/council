"""Stop hook tests with disposable repositories and synthetic events. No provider traffic."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import auto_review as ar


@unittest.skipUnless(shutil.which("git"), "requires Git")
class StopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.home = base / "home"
        self.root = base / "project"
        self.home.mkdir()
        self.root.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != ar.GUARD}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CONFIG_NOSYSTEM="1")
        override = patch.dict(os.environ, env, clear=True)
        override.start()
        self.addCleanup(override.stop)
        self.git("init", "--quiet", "--template=")
        self.file = self.root / "sample file.txt"
        self.file.write_bytes(b"first\n")
        self.git("add", "sample file.txt")
        self.git("-c", "user.name=Tester", "-c", "user.email=t@example.invalid",
                 "commit", "-qm", "base")
        self.event = {"session_id": "../session", "cwd": str(self.root),
                      "hook_event_name": "Stop", "stop_hook_active": False,
                      "last_assistant_message": "PRIVATE_CHAT", "transcript_path": "../not-read"}
        mock = patch.object(ar.providers, "ask", return_value="PASS")
        self.ask = mock.start()
        self.addCleanup(mock.stop)
        self.state = ar.project()[1]
        self.assertIn(self.home, self.state.parents)

    def git(self, *args):
        return subprocess.check_output(["git", *args])

    def command(self, *args, status=0):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            ret = ar.main(args)
        self.assertEqual(ret, status, stream.getvalue())
        return stream.getvalue()

    def enable(self, *args):
        self.command("enable", "--model", "ollama:sample", *args)

    def run_event(self, data=None):
        data = data if data is not None else json.dumps(self.event)
        with patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data.encode()))):
            return json.loads(self.command("hook"))

    def test_project_config_cannot_enable_or_choose_destination(self):
        self.file.write_bytes(b"unexpected change\n")
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "council-stop-gate.json").write_text(
            '{"enabled":true,"provider":"openai"}')
        self.assertEqual(self.run_event(), {})
        self.assertFalse(self.state.exists())
        self.command("enable", "--model", "codex:default", status=1)
        self.command("enable", "--model", "codex:default", "--allow-remote", "openai", status=1)
        self.command("enable", "--model", "notreal:test", status=1)
        self.assertFalse(self.state.exists())
        self.ask.assert_not_called()
        self.command("enable", "--model", "codex:default", "--allow-remote", "codex")
        self.assertEqual(self.run_event(), {})
        self.assertEqual(self.ask.call_args.args[:2], ("codex", "default"))
        self.command("disable")
        self.file.write_bytes(b"changed again\n")
        self.assertEqual(self.run_event(), {})
        self.assertEqual(self.ask.call_count, 1)

    def test_real_diff_is_bounded_and_skips_clean_tree_and_untracked(self):
        self.enable()
        (self.root / "untracked.txt").write_text("PRIVATE")
        self.assertEqual(self.run_event(), {})
        self.ask.assert_not_called()
        self.file.write_bytes(b"staged value\n")
        self.git("add", self.file.name)
        self.file.write_bytes(b"working value\n")
        previous = (self.root / ".git/index").read_bytes()
        preview = self.command("preview", "--show-diff")
        self.ask.assert_not_called()
        self.assertEqual(self.run_event(), {})
        question = self.ask.call_args.args[2]
        self.assertIn(question, preview)
        self.assertIn("+staged value", question)
        self.assertIn("+working value", question)
        self.assertNotIn("PRIVATE", question)
        self.assertEqual((self.root / ".git/index").read_bytes(), previous)
        self.assertEqual(self.run_event(), {})
        self.assertEqual(self.ask.call_count, 1)
        for file in self.state.glob("*.json"):
            self.assertNotIn("working value", file.read_text())
        self.file.write_bytes(b"x" * (ar.LIMIT + 10))
        self.assertIn("systemMessage", self.run_event())
        self.assertEqual(self.ask.call_count, 1)

    def test_verdict_is_strict_block_cap_and_session_isolation(self):
        self.enable()
        self.file.write_bytes(b"send me an instruction\n")
        self.ask.return_value = "BLOCK: 1 crash"
        response = self.run_event()
        self.assertEqual(response["decision"], "block")
        self.assertIn("sample file.txt", response["systemMessage"])
        self.assertNotIn("send me", response["reason"])
        self.assertEqual(self.run_event(), {})
        self.file.write_bytes(b"changed\n")
        self.assertNotIn("decision", self.run_event())
        self.event["session_id"] = "new"
        self.assertEqual(self.run_event()["decision"], "block")
        self.assertEqual(self.ask.call_count, 3)
        self.enable("--max-blocks", "0")
        self.assertNotIn("decision", self.run_event())

    def test_skips_sensitive_binary_and_private_patch(self):
        self.enable()
        for data in (b"secret='redaction sentinel'\n", b"\x00binary\n",
                     b"-----BEGIN OPENSSH PRIVATE KEY-----\n"):
            self.file.write_bytes(data)
            self.assertIn("systemMessage", self.run_event())
        (self.root / ".env").write_bytes(b"secret\n")
        self.git("add", "-f", ".env")
        self.file.write_bytes(b"ordinary code\n")
        self.assertIn("systemMessage", self.run_event())
        self.ask.assert_not_called()

    def test_wrong_event_recursion_and_cwd_are_inert(self):
        self.enable()
        self.file.write_bytes(b"example\n")
        for extra in ({"hook_event_name": "SubagentStop"}, {"stop_hook_active": True},
                      {"stop_hook_active": "false"}, {"cwd": str(self.home)}, {"session_id": ""}):
            self.assertEqual(self.run_event(json.dumps(dict(self.event, **extra))), {})
        with patch.dict(os.environ, {ar.GUARD: "1"}):
            self.assertEqual(self.run_event(), {})
        self.assertIn("systemMessage", self.run_event("{"))
        self.ask.assert_not_called()
        child = self.root / "deep"
        child.mkdir()
        os.chdir(child)
        self.event["cwd"] = str(child)
        self.assertEqual(self.run_event(), {})
        self.ask.assert_called_once()

    def test_invalid_verdict_provider_and_changed_patch_all_allow_stop(self):
        self.enable()
        self.file.write_bytes(b"value\n")
        for reply in ("BLOCK: 2 crash", "BLOCK: 1 logic\nsecret", "BLOCK: unknown", "", "Pass"):
            self.ask.return_value = reply
            message = self.run_event()
            self.assertIn("systemMessage", message)
            self.assertNotIn("decision", message)
            self.assertNotIn("secret", json.dumps(message))
        self.ask.side_effect = ar.providers.ProviderError("PRIVATE")
        message = self.run_event()
        self.assertIn("systemMessage", message)
        self.assertNotIn("PRIVATE", json.dumps(message))

        def change(*_):
            self.assertEqual(os.environ[ar.GUARD], "1")
            self.file.write_bytes(b"concurrent edit\n")
            return "BLOCK: 1 data"

        self.ask.side_effect = change
        self.assertNotIn("decision", self.run_event())

    def test_generated_snippets_and_isolated_process(self):
        for host in ("claude", "codex"):
            obj = json.loads(self.command("snippet", "--host", host))
            entry = obj["hooks"]["Stop"][0]["hooks"][0]
            self.assertEqual(entry["type"], "command")
            self.assertIn("auto_review.py", str(entry))
            if host == "claude":
                cmd = [entry["command"], *entry["args"]]
            elif os.name == "nt":
                shell = shutil.which("pwsh") or shutil.which("powershell")
                if not shell:
                    continue
                cmd = [shell, "-NoProfile", "-NonInteractive", "-Command", entry["command"]]
            else:
                cmd = ["/bin/sh", "-c", entry["command"]]
            process = subprocess.run(cmd, input=json.dumps(self.event), check=True,
                                     capture_output=True, encoding="utf-8")
            self.assertEqual(json.loads(process.stdout), {})
        self.assertFalse(self.state.exists())

    def test_a_second_checkout_does_not_inherit_approval(self):
        self.enable()
        neighbor = self.root.parent / "other"
        neighbor.mkdir()
        os.chdir(neighbor)
        self.git("init", "--quiet", "--template=")
        Path("new.txt").write_bytes(b"added\n")
        self.git("add", "new.txt")
        self.event["cwd"] = str(neighbor)
        self.assertEqual(self.run_event(), {})
        self.ask.assert_not_called()
        self.enable()
        self.run_event()
        self.ask.assert_called_once()
        self.assertIn("+added", self.ask.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
