"""Exercise subscription transports without credentials, network or actual CLI calls."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_clients
import providers

CLAUDE = b'{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty"}'
CODEX = b"Logged in using ChatGPT\n"
TRANSCRIPT = b"""{"type":"item.completed","item":{"type":"agent_message","phase":"commentary","text":"early"}}
{"type":"item.completed","item":{"type":"agent_message","phase":"final_answer","text":"done"}}
{"type":"turn.completed"}
"""
PROMPT = "Private α input $(echo danger) & %USERPROFILE%"
PNG = b"\x89PNG\r\n\x1a\nexample"


class ClientTests(unittest.TestCase):
    def setUp(self):
        command = patch("cli_clients._executable", return_value=["trusted-client"])
        run = patch("cli_clients.subprocess.run")
        self.command = command.start()
        self.run = run.start()
        self.addCleanup(command.stop)
        self.addCleanup(run.stop)

    def test_scratch_directory_under_a_repository_is_rejected(self):
        with tempfile.TemporaryDirectory() as repo:
            (Path(repo) / ".git").touch()
            scratch = Path(repo) / "scratch"
            scratch.mkdir()
            with self.assertRaisesRegex(providers.ProviderError, "outside a Git"):
                cli_clients._run("codex", ["codex"], scratch, b"", time.monotonic() + 10)
        self.run.assert_not_called()

    def simulate(self, *outputs):
        responses = iter(outputs)

        def fake(cmd, **kwargs):
            result = next(responses)
            if callable(result):
                result = result(cmd, kwargs)
            kwargs["stdout"].write(result)
            return subprocess.CompletedProcess(cmd, 0)
        self.run.side_effect = fake

    def test_explicit_availability_no_key_or_unknown_session(self):
        self.assertFalse(cli_clients.available("unknown"))
        self.command.assert_not_called()
        for provider, data, expected in (
                ("codex", CODEX, True), ("codex", b"Logged in using an API key", False),
                ("claude-cli", CLAUDE, True), ("claude-cli", b"{}", False),
                ("claude-cli", b'{"loggedIn":true,"authMethod":"apiKey"}', False),
                ("claude-cli", b"bad secret", False)):
            with self.subTest(provider=provider, expected=expected):
                self.simulate(data)
                self.assertIs(cli_clients.available(provider), expected)
                cmd = self.run.call_args.args[0]
                self.assertIn("status", cmd)
                self.assertNotIn("-p", cmd)
                self.assertEqual(self.run.call_args.kwargs["input"], b"")
        self.run.side_effect = FileNotFoundError("missing")
        self.assertFalse(cli_clients.available("codex"))

    def test_cli_seat_cannot_fall_back_to_api_credentials(self):
        self.simulate(b"Logged in using an API key")
        with self.assertRaisesRegex(providers.ProviderError, "subscription"):
            providers.ask("codex", "default", PROMPT, 8)
        self.assertEqual(self.run.call_count, 1)
        self.assertNotIn(PROMPT, str(self.run.call_args))

    def test_claude_text_uses_stdin_and_clean_process(self):
        self.simulate(CLAUDE, b'[{"type":"result","is_error":false,"result":"OK"}]')
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "secret", "CODEX_API_KEY": "secret",
                                     "CLAUDECODE": "1", "NODE_OPTIONS": "secret",
                                     "ANTHROPIC_BASE_URL": "secret", "OPENAI_BASE_URL": "secret"}):
            self.assertEqual(providers.ask("claude-cli", "sonnet", PROMPT, 12), "OK")
        command = self.run.call_args.args[0]
        self.assertNotIn(PROMPT, str(command))
        self.assertIn("--safe-mode", command)
        self.assertEqual(command[command.index("--setting-sources") + 1], "")
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertIn("--no-session-persistence", command)
        self.assertEqual(command[command.index("--model") + 1], "sonnet")
        kwargs = self.run.call_args.kwargs
        self.assertEqual(kwargs["input"], PROMPT.encode())
        self.assertEqual(kwargs["env"]["COUNCIL_AUTO_REVIEW_ACTIVE"], "1")
        self.assertIs(kwargs["shell"], False)
        self.assertFalse(Path(kwargs["cwd"]).exists())
        self.assertFalse({"ANTHROPIC_API_KEY", "CODEX_API_KEY", "CLAUDECODE", "NODE_OPTIONS",
                          "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL"} & kwargs["env"].keys())
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertLessEqual(kwargs["timeout"], 12)

    def test_claude_image_event(self):
        self.simulate(CLAUDE, b'{"type":"system"}\n{"type":"result","result":"seen","is_error":false}\n')
        self.assertEqual(providers.ask("claude-cli", "default", PROMPT, 9, images=(("image/png", PNG),)), "seen")
        cmd = self.run.call_args.args[0]
        self.assertNotIn("--model", cmd)
        self.assertEqual(cmd[cmd.index("--input-format") + 1], "stream-json")
        event = json.loads(self.run.call_args.kwargs["input"])
        self.assertEqual(event["type"], "user")
        image, text = event["message"]["content"]
        self.assertEqual(image["source"]["media_type"], "image/png")
        self.assertEqual(base64.b64decode(image["source"]["data"]), PNG)
        self.assertEqual(text["text"], PROMPT)

    def test_codex_private_image_lifetime_and_final_answer_only(self):
        def inspect(cmd, kwargs):
            self.assertIn("--ephemeral", cmd)
            self.assertIn("--ignore-user-config", cmd)
            self.assertIn("read-only", cmd)
            self.assertNotIn("--model", cmd)
            for flag in ("shell_tool", "unified_exec", "image_generation", "view_image", "hooks", "plugins"):
                self.assertEqual(cmd[cmd.index(flag) - 1], "--disable")
            self.assertIn('web_search="disabled"', cmd)
            self.assertIn("skills.include_instructions=false", cmd)
            self.assertEqual(kwargs["input"], PROMPT.encode())
            self.assertNotIn(PROMPT, str(cmd))
            self.assertEqual(cmd[-1], "-")
            root = Path(kwargs["cwd"])
            self.assertEqual(len(list(root.glob("image-*.png"))), 2)
            self.assertEqual((root / cmd[cmd.index("--image") + 1]).read_bytes(), PNG)
            self.assertEqual(cmd.count("--image"), 2)
            return TRANSCRIPT
        self.simulate(CODEX, inspect)
        answer = providers.ask("codex", "default", PROMPT, 15, images=(("image/png", PNG),)*2)
        self.assertEqual(answer, "done")
        self.assertFalse(Path(self.run.call_args.kwargs["cwd"]).exists())

    def test_failed_calls_and_truncated_streams_are_not_answers(self):
        for provider, login, bad in [
                ("claude-cli", CLAUDE, b'{"type":"result","is_error":true,"result":"secret"}'),
                ("claude-cli", CLAUDE, b'{"type":"other","result":"secret"}'),
                ("codex", CODEX, b'{"type":"turn.failed","error":"secret"}'),
                ("codex", CODEX, b'{"type":"item.completed","item":{"type":"agent_message","text":"secret"}}'),
                ("codex", CODEX, b"secret" + b"x"*providers.MAX_RESPONSE)]:
            with self.subTest(provider=provider):
                self.simulate(login, bad)
                with self.assertRaises(providers.ProviderError) as err:
                    providers.ask(provider, "model", PROMPT, 8)
                self.assertNotIn("secret", str(err.exception))
        self.run.side_effect = subprocess.TimeoutExpired("secret", 1)
        with self.assertRaises(providers.ProviderError) as err:
            providers.ask("codex", "default", PROMPT, 8)
        self.assertTrue(err.exception.retryable)
        self.assertNotIn("secret", str(err.exception))


if __name__ == "__main__":
    unittest.main()
