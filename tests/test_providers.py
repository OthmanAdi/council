import base64
import json
import os
import ssl
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import providers


LOCAL = {"details": {"format": "gguf"}}
PROMPT = "Private review α"


def response(data, status=200):
    reply = MagicMock(status=status)
    reply.__enter__.return_value = reply
    reply.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
    return reply


class ProviderTests(unittest.TestCase):
    def setUp(self):
        # Both connection types are mocked, even in tests expecting no requests.
        env = patch.dict(os.environ, {"HTTP_PROXY": "http://example.invalid",
                                      "OPENAI_API_KEY": "test-O", "GEMINI_API_KEY": "test-G",
                                      "ANTHROPIC_API_KEY": "test-A"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        for attr, name in (("local", "HTTPConnection"), ("remote", "HTTPSConnection")):
            target = patch.object(providers.http.client, name)
            setattr(self, attr, target.start())
            self.addCleanup(target.stop)

    def test_explicit_cloud_request_and_visible_text_only(self):
        cases = [
            ("openai", "api.openai.com", "/v1/responses", "Authorization", "Bearer test-O",
             {"status": "completed", "output": [{"type": "reasoning"}, {"type": "message",
              "content": [{"type": "output_text", "text": "OK"}]}]}),
            ("gemini", "generativelanguage.googleapis.com", "/v1beta/models/model:generateContent",
             "x-goog-api-key", "test-G", {"candidates": [{"finishReason": "STOP", "content": {
                 "parts": [{"text": "private", "thought": True}, {"text": "OK"}]}}]}),
            ("anthropic", "api.anthropic.com", "/v1/messages", "x-api-key", "test-A",
             {"stop_reason": "end_turn", "content": [{"type": "thinking"}, {"type": "text", "text": "OK"}]})
        ]
        for name, host, path, auth, key, answer in cases:
            with self.subTest(name=name):
                client = self.remote.return_value
                client.getresponse.return_value = response(answer)
                self.assertEqual(providers.ask(name, "model", PROMPT, 7), "OK")
                self.assertEqual(self.remote.call_args.args, (host,))
                self.assertTrue(0 < self.remote.call_args.kwargs["timeout"] <= 7)
                method, url, body, headers = client.request.call_args.args
                self.assertEqual((method, url), ("POST", path))
                self.assertIn(PROMPT, body.decode())
                self.assertNotIn(b"test-", body)
                self.assertEqual(headers[auth], key)
                self.assertEqual(str(headers).count("test-"), 1)
                if name == "openai":
                    self.assertIs(json.loads(body)["store"], False)
        self.local.assert_not_called()

    def test_ollama_checks_alias_and_sends_only_one_user_message(self):
        os.environ["OLLAMA_HOST"] = "http://localhost:11344/"
        client = self.local.return_value
        client.getresponse.side_effect = [response(LOCAL), response({"choices": [
            {"finish_reason": "stop", "message": {"content": "OK", "thinking": "private"}}]})]
        self.assertEqual(providers.ask("ollama", "custom/q:14b", PROMPT, 50), "OK")
        for call in self.local.call_args_list:
            self.assertEqual(call.args, ("127.0.0.1", 11344))
        check, chat = client.request.call_args_list
        self.assertEqual(check.args[1], "/api/show")
        self.assertEqual(json.loads(check.args[2]), {"model": "custom/q:14b"})
        self.assertEqual(chat.args[1], "/v1/chat/completions")
        self.assertEqual(json.loads(chat.args[2]), {"model": "custom/q:14b", "stream": False,
                         "temperature": 0.7, "max_tokens": 4096,
                         "messages": [{"role": "user", "content": PROMPT}]})
        self.assertEqual(chat.args[3], {"Content-Type": "application/json"})
        self.remote.assert_not_called()

    def test_invalid_targets_keys_and_limits_never_dispatch(self):
        for host in ("http://127.0.0.1@example.org", "localhost.example", "0.0.0.0", "127.0.0.1:0",
                     "127.0.0.1:99999", "http://[::1]/path", "http://example.org", "file:///test"):
            os.environ["OLLAMA_HOST"] = host
            with self.assertRaises(providers.ProviderError):
                providers.ask("ollama", "local", PROMPT, 10)
        del os.environ["OLLAMA_HOST"]
        for key in ("", "value\r\nX-Header: unsafe"):
            os.environ["OPENAI_API_KEY"] = key
            with self.assertRaises(providers.ProviderError):
                providers.ask("openai", "model", PROMPT, 10)
        for model in ("", "xyz:cloud", "xyz:5b-CLOUD", "bad?token=3"):
            with self.assertRaises(providers.ProviderError):
                providers.ask("ollama", model, PROMPT, 10)
        for timeout in (0, -1, float("nan"), float("inf"), True):
            with self.assertRaises(providers.ProviderError):
                providers.ask("anthropic", "model", PROMPT, timeout)
        for name, model, prompt in (("unknown", "model", PROMPT), ("gemini", "../id", PROMPT),
                                    ("gemini", "model", "α" * 300000), ("ollama", "local", " ")):
            with self.assertRaises(providers.ProviderError):
                providers.ask(name, model, prompt, 10)
        self.local.assert_not_called()
        self.remote.assert_not_called()

    def test_images_are_forwarded_in_each_wire_format(self):
        image = b"\x89PNG\r\n\x1a\n" + b"x" * providers.MAX_REQUEST
        data = base64.b64encode(image).decode()
        url = "data:image/png;base64," + data
        args = dict(images=(("image/png", image),))
        cases = {
            "openai": {"status": "completed", "output": [{"type": "message",
                       "content": [{"type": "output_text", "text": "OK"}]}]},
            "gemini": {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "OK"}]}}]},
            "anthropic": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "OK"}]},
            "ollama": {"choices": [{"finish_reason": "stop", "message": {"content": "OK"}}]},
        }
        for name, result in cases.items():
            with self.subTest(name=name):
                client = self.local.return_value if name == "ollama" else self.remote.return_value
                replies = [response(result)]
                if name == "ollama":
                    replies.insert(0, response({**LOCAL, "capabilities": ["vision"]}))
                client.getresponse.side_effect = replies
                self.assertEqual(providers.ask(name, "vision", PROMPT, 8, **args), "OK")
                body = json.loads(client.request.call_args.args[2])
                if name == "ollama":
                    self.assertEqual(body["messages"][0]["content"][1]["image_url"]["url"], url)
                elif name == "openai":
                    self.assertEqual(body["input"][0]["content"][1], {"type": "input_image", "image_url": url})
                elif name == "gemini":
                    self.assertEqual(body["contents"][0]["parts"][1]["inlineData"]["data"], data)
                else:
                    self.assertEqual(body["messages"][0]["content"][0]["source"]["data"], data)

    def test_image_validation_and_missing_local_vision(self):
        image = ("image/png", b"\x89PNG\r\n\x1a\n...")
        for invalid in [("image/png", b"no signature"), ("image/unknown", image[1]),
                        ("image/jpeg", "a file path"), ("image/png", image[1]+b"x"*(5*1024*1024))]:
            with self.assertRaises(providers.ProviderError):
                providers.ask("anthropic", "vision", PROMPT, 10, images=(invalid,))
        with self.assertRaises(providers.ProviderError):
            providers.ask("openai", "vision", PROMPT, 10, images=(image,)*5)
        self.remote.assert_not_called()
        self.local.return_value.getresponse.return_value = response(LOCAL)
        with self.assertRaisesRegex(providers.ProviderError, "vision"):
            providers.ask("ollama", "local", PROMPT, 10, images=(image,))
        self.assertEqual(self.local.return_value.request.call_count, 1)
        self.assertNotIn(PROMPT, str(self.local.return_value.request.call_args))

    def test_unconfirmed_or_remote_model_never_receives_brief(self):
        for metadata in ({}, {**LOCAL, "remote_host": "https://example.org"}, {**LOCAL, "remote_model": "x"}):
            self.local.reset_mock()
            client = self.local.return_value
            client.getresponse.return_value = response(metadata)
            with self.assertRaises(providers.ProviderError):
                providers.ask("ollama", "innocent", PROMPT, 10)
            client.request.assert_called_once()
            self.assertNotIn(PROMPT, client.request.call_args.args[2].decode())

    def test_redirect_rejected_and_http_errors_redacted(self):
        for status, retry in ((307, False), (401, False), (408, True), (429, True), (503, True)):
            self.remote.reset_mock()
            reply = response(PROMPT + " test-O", status)
            self.remote.return_value.getresponse.return_value = reply
            with self.assertRaises(providers.ProviderError) as error:
                providers.ask("openai", "model", PROMPT, 12)
            self.assertEqual(error.exception.retryable, retry)
            self.assertEqual(str(error.exception), f"Provider returned HTTP {status}.")
            self.remote.return_value.request.assert_called_once()
            self.remote.return_value.close.assert_called_once()
            reply.read.assert_not_called()

    def test_transport_failure_and_timeout_redacted(self):
        client = self.local.return_value
        for error in (TimeoutError, ConnectionError, ssl.SSLError):
            client.getresponse.side_effect = error(PROMPT)
            with self.assertRaises(providers.ProviderError) as caught:
                providers.ask("ollama", "local", PROMPT, 10)
            self.assertNotIn(PROMPT, str(caught.exception))
            self.assertEqual(caught.exception.retryable, error != ssl.SSLError)

    def test_malformed_oversized_refused_and_incomplete_never_score(self):
        for name, data in (("gemini", b"error test-G"), ("gemini", b"x" * (providers.MAX_RESPONSE + 1)),
                           ("gemini", {"candidates": []}), ("gemini", {"candidates": [{"finishReason": "MAX_TOKENS"}]}),
                           ("anthropic", {"stop_reason": "max_tokens"}), ("openai", {"status": "incomplete"}),
                           ("openai", {"status": "completed", "output": []}), ("openai", {"error": PROMPT}),
                           ("ollama", {"choices": [{"finish_reason": "length"}]})):
            with self.subTest(name=name):
                reply = response(data)
                self.remote.return_value.getresponse.return_value = reply
                self.local.return_value.getresponse.side_effect = [response(LOCAL), reply]
                with self.assertRaises(providers.ProviderError) as error:
                    providers.ask(name, "model", PROMPT, 12)
                self.assertFalse(error.exception.retryable)
                self.assertNotIn(PROMPT, str(error.exception))
                self.assertNotIn("test-G", str(error.exception))
                reply.read.assert_called_once_with(providers.MAX_RESPONSE + 1)
