"""One request for an explicitly selected council seat. No discovery or retries."""
from __future__ import annotations

import base64
import http.client
import json
import os
import re
import ssl
import time

PROVIDERS = ("ollama", "openai", "gemini", "anthropic", "claude-cli", "codex")
MAX_REQUEST = 512 * 1024
MAX_RESPONSE = 1024 * 1024
MAX_TOKENS = 4096
MAX_IMAGES = 4
MAX_TOTAL_BYTES = 10 * 1024 * 1024


class ProviderError(Exception):
    """Only these short, static diagnostics are safe to put into a run log."""

    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def _validate_images(provider, images):
    if not isinstance(images, (tuple, list)) or len(images) > MAX_IMAGES:
        raise ProviderError("Supply at most four screenshots.")
    total = 0
    for image in images:
        if not isinstance(image, (tuple, list)) or len(image) != 2 or not isinstance(image[1], bytes):
            raise ProviderError("Supply image bytes with a MIME type.")
        mime, data = image
        if not ((mime == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
                or (mime == "image/jpeg" and data.startswith(b"\xff\xd8\xff"))
                or (mime == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP")
                or (mime == "image/gif" and data.startswith((b"GIF87a", b"GIF89a")))):
            raise ProviderError("Use a PNG, JPEG, WebP or GIF with matching image bytes.")
        if mime == "image/gif" and provider in ("codex", "ollama", "gemini"):
            raise ProviderError("This seat needs a still PNG, JPEG or WebP screenshot.")
        if provider in ("anthropic", "claude-cli") and len(data) > 5 * 1024 * 1024:
            raise ProviderError("Keep Claude screenshots within 5 MiB per image.")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise ProviderError("Keep all screenshots within 10 MiB combined.")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _content(provider, prompt, images):
    if not images:
        return [{"text": prompt}] if provider == "gemini" else prompt
    if provider in ("anthropic", "claude-cli"):
        parts = [{"type": "image", "source": {"type": "base64", "media_type": mime, "data": _b64(data)}}
                 for mime, data in images]
        return [*parts, {"type": "text", "text": prompt}]
    if provider == "gemini":
        return [{"text": prompt}, *({"inlineData": {"mimeType": mime, "data": _b64(data)}}
                                    for mime, data in images)]
    urls = [f"data:{mime};base64,{_b64(data)}" for mime, data in images]
    if provider == "openai":
        parts = [{"type": "input_text", "text": prompt},
                 *({"type": "input_image", "image_url": url} for url in urls)]
        return [{"role": "user", "content": parts}]
    return [{"type": "text", "text": prompt},
            *({"type": "image_url", "image_url": {"url": url}} for url in urls)]


def _key(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.isascii() or not value.isprintable() or not value or " " in value:
        raise ProviderError(f"Set a valid {name} for this seat.")
    return value


def _post(host: str, path: str, payload: dict, headers: dict, deadline: float,
          *, local_port: int | None = None, images=()) -> dict:
    """Direct connections never consult proxy settings or follow redirects."""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    # Exempt only the exact size of the separately bounded base64 bytes.
    if len(data) > MAX_REQUEST + sum(4 * ((len(blob) + 2) // 3) for _, blob in images):
        raise ProviderError("Request exceeds 512 KiB. Shorten the evidence pack.")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ProviderError("Request timed out.", retryable=True)
    if local_port is None:
        connection = http.client.HTTPSConnection(host, timeout=remaining)
    else:
        connection = http.client.HTTPConnection(host, local_port, timeout=remaining)
    try:
        connection.request("POST", path, data, {"Content-Type": "application/json", **headers})
        with connection.getresponse() as response:
            status = response.status
            if status != 200:
                # Status text and response bodies may echo the key or the brief.
                transient = status in (408, 429) or 500 <= status <= 599
                raise ProviderError(f"Provider returned HTTP {status}.", retryable=transient)
            body = response.read(MAX_RESPONSE + 1)
    finally:
        connection.close()
    if len(body) > MAX_RESPONSE:
        raise ProviderError("Response exceeds 1 MiB.")
    result = json.loads(body)
    if not isinstance(result, dict) or result.get("error"):
        raise ProviderError("Invalid response or provider error.")
    return result


def _ollama(model: str, prompt: str, deadline: float, schema: dict | None, images) -> str:
    address = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    match = re.fullmatch(r"(?:http://)?(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?/?", address)
    if not match or not 1 <= int(match[2] or 11434) <= 65535:
        raise ProviderError("OLLAMA_HOST must be an HTTP loopback address, e.g. http://127.0.0.1:11434.")
    host = "::1" if match[1] == "[::1]" else "127.0.0.1"
    port = int(match[2] or 11434)
    if "cloud" in model.lower():
        raise ProviderError("Choose a local Ollama model.")
    # An unremarkable name can be a local alias for a remote-backed model.
    info = _post(host, "/api/show", {"model": model}, {}, deadline, local_port=port)
    if info.get("remote_host") or info.get("remote_model") or not info.get("details", {}).get("format"):
        raise ProviderError("Cannot confirm local Ollama weights. Choose a local model.")
    if images and "vision" not in info.get("capabilities", []):
        raise ProviderError("Ollama did not confirm vision support for this model.")
    messages = [{"role": "user", "content": _content("ollama", prompt, images)}]
    request = {"model": model, "messages": messages, "stream": False,
               "temperature": 0.7, "max_tokens": MAX_TOKENS}
    if schema is not None:
        request["response_format"] = {"type": "json_schema",
                                      "json_schema": {"name": "review", "strict": True, "schema": schema}}
    result = _post(host, "/v1/chat/completions", request, {}, deadline, local_port=port, images=images)
    choice = result["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ProviderError("Ollama returned an incomplete answer.")
    return choice["message"]["content"]


def _cloud(provider: str, model: str, prompt: str, deadline: float, images) -> str:
    content = _content(provider, prompt, images)
    if provider == "openai":
        result = _post("api.openai.com", "/v1/responses",
                       {"model": model, "input": content, "store": False, "max_output_tokens": MAX_TOKENS},
                       {"Authorization": "Bearer " + _key("OPENAI_API_KEY")}, deadline, images=images)
        if result["status"] != "completed":
            raise ProviderError("OpenAI returned an incomplete answer.")
        return "\n".join(part["text"] for item in result["output"] if item["type"] == "message"
                         for part in item["content"] if part["type"] == "output_text")
    if provider == "gemini":
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", model):
            raise ProviderError("Use a bare Gemini model ID without a path.")
        result = _post("generativelanguage.googleapis.com", f"/v1beta/models/{model}:generateContent",
                       {"contents": [{"parts": content}],
                        "generationConfig": {"maxOutputTokens": MAX_TOKENS}},
                       {"x-goog-api-key": _key("GEMINI_API_KEY")}, deadline, images=images)
        candidate = result["candidates"][0]
        if candidate["finishReason"] != "STOP":
            raise ProviderError("Gemini returned an incomplete answer.")
        return "\n".join(part["text"] for part in candidate["content"]["parts"]
                         if "text" in part and not part.get("thought"))
    result = _post("api.anthropic.com", "/v1/messages",
                   {"model": model, "max_tokens": MAX_TOKENS,
                    "messages": [{"role": "user", "content": content}]},
                   {"x-api-key": _key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"}, deadline,
                   images=images)
    if result["stop_reason"] != "end_turn":
        raise ProviderError("Anthropic returned an incomplete answer.")
    return "\n".join(part["text"] for part in result["content"] if part["type"] == "text")


def ask(provider: str, model: str, prompt: str, timeout: float, *, schema=None, images=()) -> str:
    """Send just this prompt and (MIME, bytes) pairs after the caller authorizes the transfer."""
    if provider not in PROVIDERS:
        raise ProviderError("Unknown provider.")
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,199}", model):
        raise ProviderError("Supply an explicit model ID.")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_REQUEST:
        raise ProviderError("Supply a nonempty prompt within the 512 KiB request limit.")
    if type(timeout) not in (int, float) or not 0 < timeout <= 3600:
        raise ProviderError("Timeout must be positive and at most 3600 seconds.")
    _validate_images(provider, images)
    deadline = time.monotonic() + timeout
    try:
        if len(prompt.encode("utf-8")) > MAX_REQUEST:
            raise ProviderError("Request exceeds 512 KiB. Shorten the evidence pack.")
        if provider in ("claude-cli", "codex"):
            if __package__:
                from . import cli_clients
            else:
                import cli_clients
            answer = cli_clients.ask(provider, model, prompt, deadline, images)
        elif provider == "ollama":
            answer = _ollama(model, prompt, deadline, schema, images)
        else:
            answer = _cloud(provider, model, prompt, deadline, images)
        if not isinstance(answer, str) or not answer.strip():
            raise ProviderError("Provider returned no usable text.")
        answer.encode("utf-8")  # Reject unpaired surrogates before writing the report.
        return answer.strip()
    except ssl.SSLError:
        raise ProviderError("TLS connection failed.") from None
    except TimeoutError:
        raise ProviderError("Request timed out.", retryable=True) from None
    except (OSError, http.client.HTTPException):
        raise ProviderError("Provider connection failed.", retryable=True) from None
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError):
        raise ProviderError("Invalid request or unsupported provider response.") from None
