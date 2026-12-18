"""Portable context tests. All chat examples here are synthetic."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import context_pack as pack

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUB"
                       "AScY42YAAAAASUVORK5CYII=")


class ContextTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        self.root.mkdir()
        self.parser = argparse.ArgumentParser()
        pack.add_arguments(self.parser)

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path

    def collect(self, *args, question="How does login work?"):
        return pack.collect(self.parser.parse_args(["--root", str(self.root), *map(str, args)]), question)

    def test_explicit_only_and_no_writes(self):
        self.put("secret.json", '{"secret":"never read"}')
        with patch.object(pack, "_read", side_effect=AssertionError), patch.object(pack, "_tracked", side_effect=AssertionError):
            self.assertEqual(self.collect(question="  hello  "), ("  hello  ", (), []))
        self.assertEqual(list(self.root.iterdir()), [self.root / "secret.json"])

    def test_manual_files_relative_and_external(self):
        self.put("notes/naïve.txt", "a detail ✓")
        outside = self.put("../brief.md", "external artifact").resolve()
        text, images, manifest = self.collect("--file", "notes/naïve.txt", "--file", outside,
                                              "--file", "notes/naïve.txt")
        self.assertFalse(images)
        self.assertEqual([(row["kind"], row["name"]) for row in manifest],
                         [("file", "notes/naïve.txt"), ("file", "brief.md")])
        self.assertNotIn(str(self.root.parent), text)
        self.assertIn("external artifact", text)
        self.assertEqual(text.count("a detail ✓"), 1)
        self.assertEqual(manifest[0]["bytes"], len("a detail ✓".encode()))
        self.assertEqual(manifest[0]["sha256"], hashlib.sha256("a detail ✓".encode()).hexdigest())

    def test_reject_unsafe_paths_sizes_binary_and_secrets(self):
        for name in (".env", ".env.local", "src/credentials.json", "auth.json", ".git/config",
                     "secrets.yml", ".ssh/id_ed25519", "backup.pem", "private_key.json", "../outside"):
            self.put(name, "DANGER")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.collect("--file", name)
        for data in (b"text\x00more", b"\xff", b"", b"-----BEGIN OPENSSH PRIVATE KEY-----",
                     bytes(pack.MAX_TEXT + 1)):
            self.put("bad.txt", data)
            with self.assertRaises(ValueError):
                self.collect("--file", "bad.txt")
        self.put("big.md", "a" * (pack.MAX_TEXT // 2))
        self.put("bigger.md", "a" * (pack.MAX_TEXT // 2))
        with self.assertRaises(ValueError):
            self.collect("--file", "big.md", "--file", "bigger.md")
        with self.assertRaises(ValueError):
            self.collect("--file", "missing.txt")

    def test_redact_common_credential_patterns_before_hashing(self):
        lines = ["Authorization: Bearer DROP_me", 'export EXAMPLE_API_KEY="DROP_me"',
                 "AWS_SECRET_ACCESS_KEY=DROP_me", "secret_key='DROP_me'", "xoxb-" + "DROP_me" * 4,
                 "http://user:DROP_me@site", "sk-" + "DROP_me" * 5, "footer"]
        self.put("details.txt", "\n".join(lines))
        text, _, manifest = self.collect("--file", "details.txt")
        self.assertIn("footer", text)
        self.assertIn("[REDACTED]", text)
        self.assertNotIn("DROP_me", text)
        self.assertNotEqual(manifest[0]["sha256"], hashlib.sha256("\n".join(lines).encode()).hexdigest())

    def test_symlinked_paths_and_parents(self):
        target = self.put("../assets/safe-looking.md", "private").resolve()
        try:
            (self.root / "link.md").symlink_to(target)
            (self.root / "join").symlink_to(target.parent, target_is_directory=True)
        except OSError as exc:
            if os.name != "nt" or not shutil.which("powershell"):
                self.skipTest(f"Cannot create links: {exc}")
            # Windows may disallow unprivileged symlinks but permit a junction.
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "New-Item -ItemType Junction -Path join -Target $env:COUNCIL_TEST_TARGET"],
                           env={**os.environ, "COUNCIL_TEST_TARGET": str(target.parent)}, cwd=self.root,
                           check=True, stdout=subprocess.DEVNULL)
        for path in ("link.md", "join/safe-looking.md"):
            with self.assertRaises(ValueError):
                self.collect("--file", path)

    def test_valid_images_and_aggregate_limits(self):
        self.put("a.PNG", PNG)
        self.put("b.png", PNG)
        text, images, m = self.collect("--image", "a.PNG", "--image", "b.png")
        self.assertEqual(text, "How does login work?")
        self.assertEqual(images, (("image/png", PNG), ("image/png", PNG)))
        self.assertEqual([x["bytes"] for x in m], [len(PNG)] * 2)
        self.assertEqual(m[0]["sha256"], hashlib.sha256(PNG).hexdigest())
        with self.assertRaises(ValueError):
            self.collect(*(["--image", "a.PNG"] * 5))
        with patch.object(pack, "MAX_IMAGES", len(PNG) + 1), self.assertRaises(ValueError):
            self.collect("--image", "a.PNG", "--image", "b.png")
        for path, data in [("a.gif", PNG), ("f.png", PNG[:25]), ("x.svg", b"<svg/>"), ("image.jpg", b"text")]:
            self.put(path, data)
            with self.assertRaises(ValueError):
                self.collect("--image", path)

    def test_generic_messages_last_user_turn(self):
        events = [{"role": "user", "content": "DROP old user"}, {"role": "assistant", "content": "DROP old reply"},
                  {"role": "user", "content": "current Ω"}, {"role": "assistant", "content": "DROP progress",
                  "phase": "commentary"}, {"role": "system", "content": "DROP system"},
                  {"role": "assistant", "content": "current answer", "phase": "final_answer"}]
        for body in (events, {"messages": events}):
            self.put("chat.json", json.dumps(body))
            text, _, m = self.collect("--chat", "chat.json", "--turns", "1")
            self.assertNotIn("DROP", text)
            self.assertIn("current Ω", text)
            self.assertIn("current answer", text)
            self.assertEqual(m[0]["kind"], "chat")

    def test_claude_blocks_and_tool_traffic(self):
        def event(role, content, **fields):
            return {"type": role, "message": {"role": role, "content": content}, **fields}

        records = [event("user", "visible question"),
                   event("assistant", [{"type": "thinking", "thinking": "DROP thought"},
                                       {"type": "tool_use", "input": "DROP tool input"}]),
                   event("user", [{"type": "tool_result", "content": "DROP result"}]),
                   event("user", "DROP other session", isSidechain=True),
                   event("assistant", [{"type": "text", "text": "visible answer"},
                                       {"type": "thinking", "thinking": "DROP thought"}]),
                   event("user", "<command-name>DROP</command-name>"),
                   event("user", "DROP internal summary", isMeta=True)]
        self.put("chat.jsonl", "\n".join(json.dumps(r) for r in records))
        text = self.collect("--chat", "chat.jsonl")[0]
        self.assertIn("visible question", text)
        self.assertIn("visible answer", text)
        self.assertNotIn("DROP", text)

    def test_codex_filters_and_event_fallback(self):
        def msg(role, content, **fields):
            return {"type": "response_item", "payload": {"type": "message", "role": role,
                    "content": [{"type": "input_text" if role == "user" else "output_text", "text": content}],
                    **fields}}

        records = [msg("developer", "DROP developer"), msg("user", "# AGENTS.md instructions DROP"),
                   msg("user", "visible question"), msg("assistant", "DROP commentary", phase="commentary"),
                   {"type": "response_item", "payload": {"type": "function_call_output", "output": "DROP result"}},
                   {"type": "response_item", "payload": {"type": "reasoning", "summary": "DROP summary"}},
                   msg("assistant", "visible reply", phase="final_answer")]
        mirrored = [{"type": "event_msg", "payload": {"type": k, "message": message}}
                    for k, message in [("user_message", "visible question"), ("agent_message", "visible reply")]]
        for events in (mirrored, records + mirrored):
            self.put("codex.jsonl", "\n".join(json.dumps(r) for r in events))
            text = self.collect("--chat", "codex.jsonl")[0]
            self.assertNotIn("DROP", text)
            self.assertEqual(text.count("visible question"), 1)
            self.assertEqual(text.count("visible reply"), 1)

    def test_invalid_export_and_limits(self):
        for lines in ("{bad", "[]", '{"role":"user","content": "x"}\nbroken',
                      '[{"sessionId":"alpha","role":"user","content":"first"},'
                      '{"sessionId":"beta","role":"user","content":"second"}]'):
            self.put("bad.jsonl", lines)
            with self.assertRaises(ValueError):
                self.collect("--chat", "bad.jsonl")
        with self.assertRaises(ValueError):
            self.collect("--turns", "4")
        self.put("text.json", '[{"role":"user","content":"visible"}]')
        for n in ("0", "101"):
            with self.assertRaises(ValueError):
                self.collect("--chat", "text.json", "--turns", n)

    def test_chat_command_boundary_redaction_and_raw_file_guard(self):
        events = [{"role": "user", "content": "API_KEY=DROP"},
                  {"role": "assistant", "content": "retained answer"},
                  {"role": "user", "content": "/status"},
                  {"role": "assistant", "content": "DROP command result"},
                  {"type": "response_item", "payload": {"type": "function_call_output", "output": "DROP"}}]
        self.put("history.jsonl", "\n".join(json.dumps(e) for e in events))
        with self.assertRaisesRegex(ValueError, "--chat"):
            self.collect("--file", "history.jsonl")
        text, _, _ = self.collect("--chat", "history.jsonl")
        self.assertIn("[REDACTED]", text)
        self.assertIn("retained answer", text)
        self.assertNotIn("DROP", text)
        self.assertNotIn("/status", text)
        self.put("client.py", 'send({"role":"user","content":prompt})')
        self.assertIn("send(", self.collect("--file", "client.py")[0])

    def test_last_ten_user_exchanges_by_default(self):
        self.put("history.json", json.dumps([{"role": "user", "content": f"message {i:02}"} for i in range(12)]))
        text = self.collect("--chat", "history.json")[0]
        self.assertNotIn("message 01", text)
        self.assertIn("message 02", text)
        self.assertIn("message 11", text)
        self.assertEqual(text.count("message "), 10)

    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_auto_context_filters_tracked_paths_and_caps_files(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "--quiet", "--template="], cwd=self.root, env=env, check=True)
        for n in range(7):
            self.put(f"src/auth/router{n}.ts", f"public {n}")
        self.put("src/auth.ts", "handler")
        self.put("src/auth/credentials.json", "DROP credentials")
        self.put("src/auth/notes.txt", b"DROP binary\x00")
        self.put("src/auth.big.md", "DROP" * 12_000)
        self.put("src/other.js", "DROP unrelated")
        subprocess.run(["git", "add", "."], cwd=self.root, env=env, check=True)
        self.put("auth.jsonl", "DROP untracked")
        self.put("auth.md", "DROP untracked")
        text, _, manifest = self.collect("--auto-context", question="Review authentication")
        self.assertEqual(len(manifest), 5)
        self.assertTrue(all(entry["kind"] == "auto" for entry in manifest))
        self.assertIn("handler", text)
        self.assertNotIn("DROP", text)
        self.assertLessEqual(len(text.encode()), pack.MAX_AUTO + len("Review authentication"))

    def test_bad_repository_is_an_error(self):
        with self.assertRaises(ValueError):
            self.collect("--auto-context", question="authentication")
