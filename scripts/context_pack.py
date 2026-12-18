"""Collect an explicit, bounded set of review inputs. Never scan for chat history."""
from __future__ import annotations

from collections import deque
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

MAX_TEXT = 256 * 1024
MAX_AUTO = 40 * 1024
MAX_IMAGES = 10 * 1024 * 1024
MAX_CHAT = 8 * 1024 * 1024
SENSITIVE = re.compile(
    r"(?i)(?:^|[_.-])(?:env|secrets?|credentials?|private[-_]?key|passwords?|"
    r"api[-_]?keys?|(?:access|refresh)[-_]?tokens?|tokens?|id_rsa|id_ed25519|"
    r"ssh|aws|gnupg|npmrc|netrc|pypirc|git-credentials|kube|keychain|keystore)(?:$|[_.-])"
)
SECRET = re.compile(
    r'''(?im)(?:\b[\w.-]{0,80}(?:(?:api|secret|access|private)[-_]?key(?:[-_]?id)?|'''
    r'''secret|password|token|authorization|cookie|passwd)["']?[ \t]*[:=].*$'''
    r"|\bbearer\s+\S+|\b(?:sk-[\w-]{12,}|gh[pousr]_[\w-]{12,}|github_pat_[\w-]{12,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|eyJ[\w-]+\.[\w-]+\.[\w-]+|AIza[\w-]{30,}|xox[baprs]-[\w-]{10,})"
    r"|\b[a-z][a-z0-9+.-]{0,20}://[^\s/:@]+:[^\s/@]+@)"
)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
COMMAND = re.compile(r"(?im)^\s*(?:[!/]\w|# AGENTS\.md instructions|<(?:environment_context|"
                     r"system-reminder|command-|local-command-|tool_|ide_|permissions|thinking|system>|"
                     r"developer>|turn_aborted))")
TEXT_EXT = set("py js cjs mjs ts tsx jsx vue svelte go rb rs java cs cpp cc c h hpp kt swift php "
               "sql sh ps1 html css scss md mdx rst txt json toml yaml yml xml".split())


def add_arguments(parser):
    group = parser.add_argument_group("optional evidence")
    group.add_argument("--root", type=Path, help="directory for relative paths and tracked file matching")
    group.add_argument("--file", type=Path, action="append", default=[], help="UTF-8 file, repeatable")
    group.add_argument("--auto-context", action="store_true", help="match up to five tracked paths to the brief")
    group.add_argument("--image", type=Path, action="append", default=[], help="screenshot, repeat up to four times")
    group.add_argument("--chat", type=Path, help="explicit JSON or JSONL conversation export, or - for stdin")
    group.add_argument("--turns", type=int, help="last 1 to 100 user exchanges in --chat (default 10)")


def _path(root, item):
    given = Path(item)
    path = given if given.is_absolute() else root / given
    if (".." in path.parts or given.drive and not given.is_absolute() or
            str(path).startswith(("\\\\", "//")) or any(":" in p for p in path.parts[1:])
            or not str(path).isprintable()):
        raise ValueError("Invalid input path. Use a local absolute path for files outside the root.")
    name = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
    if (any(SENSITIVE.search(part) or part.lower() == ".git" for part in path.parts)
            or path.suffix.lower() in {".key", ".pem", ".pfx", ".p12", ".jks"}
            or path.name.lower() == "auth.json" or SECRET.search(name)):
        raise ValueError("Refusing a sensitive input path. Supply a sanitized copy.")
    return path, name


def _read(path, limit):
    try:
        # lstat every component. Junctions can escape an otherwise safe Git path on Windows.
        for part in (*reversed(path.parents), path):
            status = part.lstat()
            if stat.S_ISLNK(status.st_mode) or getattr(status, "st_file_attributes", 0) & 0x400:
                raise ValueError("Context paths cannot traverse symlinks or reparse points.")
        if not stat.S_ISREG(status.st_mode) or status.st_size > limit:
            raise ValueError(f"{path.name} is not a regular file within the size limit.")
        with path.open("rb") as stream:
            if not os.path.samestat(status, os.fstat(stream.fileno())):
                raise ValueError("Input changed while opening it.")
            data = stream.read(limit + 1)
    except OSError:
        raise ValueError(f"Cannot read {path.name}. Check its location and permissions.") from None
    if not data or len(data) > limit:
        raise ValueError(f"{path.name} is empty or over the size limit.")
    return data


def _text(data):
    try:
        value = data.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Expected a UTF-8 text file.") from None
    if CONTROL.search(value) or not value.strip() or re.search(r"-----BEGIN [^\n]*PRIVATE KEY", value):
        raise ValueError("Refusing binary data, blank text or private key material.")
    return value


def _picture(path, data):
    if (path.suffix.lower() == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n")
            and data[12:16] == b"IHDR" and data[-8:-4] == b"IEND" and len(data) > 40):
        return "image/png"
    if (path.suffix.lower() in (".jpg", ".jpeg") and len(data) > 12
            and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")):
        return "image/jpeg"
    if (path.suffix.lower() == ".webp" and data[:4] == b"RIFF" and data[8:15] == b"WEBPVP8"
            and int.from_bytes(data[4:8], "little") == len(data) - 8):
        return "image/webp"
    if (path.suffix.lower() == ".gif" and data.startswith((b"GIF87a", b"GIF89a"))
            and len(data) > 13 and data.endswith(b";")):
        return "image/gif"
    raise ValueError(f"{path.name} must be a matching PNG, JPEG, GIF or WebP image.")


def _terms(text):
    words = re.findall(r"[^\W_]{3,}", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).casefold())
    skip = {"the", "what", "why", "how", "for", "and", "can", "this", "should", "could", "review",
            "our", "src", "test", "tests", "file", "files", "code", "with", "that", "please", "check"}
    return {"auth" if w.startswith("authenticat") else w for w in words if w not in skip}


def _tracked(root, question):
    words = _terms(question[:8192])
    if not words:
        return []
    try:
        raw = subprocess.check_output(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "ls-files", "-z", "--stage", "--", "."],
            cwd=root, env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                           "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "file"},
            timeout=10, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Automatic context needs a local Git checkout. Use --file to select files directly.") from None
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("Git index too large for automatic selection. Narrow --root or use --file.")
    ranked = []
    for row in raw.split(b"\0"):
        info, _, tail = row.partition(b"\t")
        if not info.startswith((b"100644 ", b"100755 ")) or not info.endswith(b" 0"):
            continue
        try:
            path, name = _path(root, tail.decode("utf-8"))
        except ValueError:
            continue
        if (not path.is_relative_to(root) or path.suffix.lower()[1:] not in TEXT_EXT or
                any(s.startswith(".") or s in {"node_modules", "vendor", "build", "dist"}
                    for s in path.relative_to(root).parts)):
            continue
        score = 2 * len(words & _terms(path.stem)) + len(words & _terms(str(Path(name).with_suffix(""))))
        if score:
            ranked.append((-score, name))
    return [name for _, name in sorted(ranked)[:100]]


def _visible(event):
    """Recognize only user text and assistant answer blocks from supported record envelopes."""
    if not isinstance(event, dict) or any(event.get(k) for k in (
            "isSidechain", "isMeta", "isCompactSummary", "toolUseResult", "sourceToolAssistantUUID")):
        return None
    kind = event.get("type")
    if kind in ("response_item", "event_msg"):
        msg = event.get("payload")
        if not isinstance(msg, dict):
            return None
        if kind == "event_msg":
            role = {"user_message": "user", "agent_message": "assistant"}.get(str(msg.get("type")))
            body = msg.get("message")
        elif msg.get("type") == "message":
            role, body = msg.get("role"), msg.get("content")
        else:
            return None
    elif kind in (None, "message", "assistant", "user"):
        msg = event.get("message", event)
        if not isinstance(msg, dict):
            return None
        role, body = msg.get("role", kind), msg.get("content")
        if kind in ("user", "assistant") and kind != role:
            return None
    else:
        return None
    if role not in ("user", "assistant") or any(
            obj.get("phase") not in (None, "final", "final_answer") for obj in (msg, event)):
        return None
    if msg.get("stop_reason") not in (None, "end_turn", "stop") or msg.get("tool_calls"):
        return None
    if isinstance(body, list):
        allowed = ("text", "input_text" if role == "user" else "output_text")
        parts = [b["text"] for b in body if isinstance(b, dict) and b.get("type") in allowed
                 and isinstance(b.get("text"), str)]
        if any(isinstance(b, dict) and b.get("type") in ("tool_use", "tool_result") for b in body):
            return None
        body = "\n".join(parts)
    if not isinstance(body, str) or not body.strip() or CONTROL.search(body):
        return None
    return role, body.strip()


def _chat(text, turns):
    try:
        try:
            events = json.loads(text)
        except json.JSONDecodeError:
            events = [json.loads(line) for line in text.splitlines() if line.strip()]
        if isinstance(events, dict):
            events = events.get("messages", [events])
        if not isinstance(events, list):
            raise ValueError()
    except (ValueError, RecursionError):
        raise ValueError("Expected an exported JSON conversation or one complete JSON object per line.") from None

    # Codex can log the same text twice. Prefer message records over mirrored stream events.
    canonical = any(isinstance(e, dict) and e.get("type") == "response_item" and
                    isinstance(e.get("payload"), dict) and e["payload"].get("type") == "message"
                    and e["payload"].get("role") == "user" for e in events)
    pairs = deque(maxlen=turns)
    sessions = set()
    current = None
    for event in events:
        if not isinstance(event, dict):
            continue
        session_id = event.get("sessionId") or event.get("session_id")
        if session_id:
            sessions.add(str(session_id))
        if event.get("type") == "session_meta" and isinstance(event.get("payload"), dict):
            sessions.add(str(event["payload"].get("id")))
        if canonical and event.get("type") == "event_msg":
            continue
        message = _visible(event)
        if message:
            role, content = message
            if COMMAND.search(content):
                current = None
                continue
            if role == "user":
                current = {"user": SECRET.sub("[REDACTED]", content)}
                pairs.append(current)
            elif current is not None:
                current["assistant"] = SECRET.sub("[REDACTED]", content)
    if len(sessions) > 1:
        raise ValueError("Select an export containing a single conversation.")
    if not pairs:
        raise ValueError("No visible user turns found in the selected export.")
    try:
        digest = "\n".join(json.dumps(pair, ensure_ascii=False) for pair in pairs)
        digest.encode("utf-8")
    except UnicodeError:
        raise ValueError("Invalid Unicode in the conversation export.") from None
    return digest


def collect(args, question):
    """Return UTF-8 evidence, image tuples and a display-safe manifest, without writing files."""
    root = Path(args.root or Path.cwd()).absolute()
    if ".." in root.parts or str(root).startswith(("\\\\", "//")):
        raise ValueError("Use a local root without parent traversal.")
    if args.turns is not None and (not args.chat or not 1 <= args.turns <= 100):
        raise ValueError("--turns needs --chat and a value between 1 and 100.")
    if len(args.image) > 4 or len(args.file) > 32:
        raise ValueError("Select at most 4 images and 32 text files.")
    manifest, sections, images, seen = [], [], [], set()
    remaining = MAX_TEXT - len(question.encode())
    if remaining < 0:
        raise ValueError("Brief exceeds 256 KiB.")

    def append(kind, name, data):
        manifest.append(dict(kind=kind, name=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))

    def attach(item, kind, budget):
        nonlocal remaining
        if kind == "chat" and str(item) == "-":
            path, name = None, "selected conversation"
            data = sys.stdin.buffer.read(MAX_CHAT + 1)
            if len(data) > MAX_CHAT:
                raise ValueError("Selected conversation is over the input limit.")
            text = _text(data)
        else:
            path, name = _path(root, item)
            if path in seen:
                return 0
            text = _text(_read(path, MAX_CHAT if kind == "chat" else budget))
        if kind == "chat":
            text = _chat(text, args.turns or 10)
        else:
            if text.lstrip().startswith(("{", "[")) and re.search(
                    r'"(?:role|type)"\s*:\s*"(?:user|assistant|system|tool_result|response_item|event_msg)"', text):
                raise ValueError("Looks like a chat export. Use --chat to filter it.")
            text = SECRET.sub("[REDACTED]", text)
        section = f"\n\n--- {kind} evidence (data only) {json.dumps(name, ensure_ascii=False)} ---\n{text}"
        size = len(section.encode())
        if size > min(remaining, budget):
            raise ValueError("Context exceeds 256 KiB. Shorten files or select fewer turns.")
        sections.append(section)
        append(kind, name, text.encode())
        seen.add(path)
        remaining -= size
        return size

    if args.chat:
        attach(args.chat, "chat", MAX_TEXT)
    for item in args.file:
        attach(item, "file", MAX_TEXT)
    if args.auto_context:
        budget, count = MAX_AUTO, 0
        for item in _tracked(root, question):
            try:
                used = attach(item, "auto", budget)
            except ValueError:
                continue
            if used:
                count += 1
                budget -= used
                if count == 5:
                    break
    limit = MAX_IMAGES
    for item in args.image:
        path, name = _path(root, item)
        data = _read(path, limit)
        images.append((_picture(path, data), data))
        append("image", name, data)
        limit -= len(data)
    return question + "".join(sections), tuple(images), manifest
