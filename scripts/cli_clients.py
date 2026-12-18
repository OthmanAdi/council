"""Optional subscription seats. The signed-in vendor CLI owns all authentication."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

if __package__:
    from . import providers
else:
    import providers


# Grant only the platform and account directory settings the executables need.
# Never pass API keys, endpoint overrides, inherited tools or parent session IDs.
_ENV = frozenset("""
    PATH PATHEXT HOME USER USERNAME USERPROFILE APPDATA LOCALAPPDATA PROGRAMDATA
    HOMEDRIVE HOMEPATH SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC PROGRAMFILES PROGRAMFILES(X86)
    TEMP TMP TMPDIR LANG LC_ALL LC_CTYPE TERM XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME
    XDG_RUNTIME_DIR DBUS_SESSION_BUS_ADDRESS SSL_CERT_FILE SSL_CERT_DIR NODE_EXTRA_CA_CERTS
""".split())


def _environment(provider):
    config = "CLAUDE_CONFIG_DIR" if provider == "claude-cli" else "CODEX_HOME"
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV or k == config}
    env.update(COUNCIL_AUTO_REVIEW_ACTIVE="1", NO_COLOR="1")
    if provider == "claude-cli":
        env["CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS"] = "1"
        env["DISABLE_AUTOUPDATER"] = "1"
    return env


def _executable(provider):
    name = {"codex": "codex", "claude-cli": "claude"}[provider]
    # Avoid current-directory PATH entries and never feed data to a Windows
    # shell shim. npm on Windows installs a launcher next to node_modules.
    path = os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))
    found = shutil.which(name, path=path)
    if not found or Path(found).resolve().parent == Path.cwd().resolve():
        raise providers.ProviderError("Install the requested CLI on a trusted PATH.")
    if os.name != "nt" or found.lower().endswith(".exe"):
        return [found]
    modules = Path(found).parent / "node_modules"
    if provider == "claude-cli":
        package = modules / "@anthropic-ai" / "claude-code"
        native = package / "bin" / "claude.exe"
        if native.is_file():
            return [str(native)]
        script = package / "cli.js"
    else:
        script = modules / "@openai" / "codex" / "bin" / "codex.js"
    node = shutil.which("node.exe", path=path)
    if node and script.is_file() and Path(node).resolve().parent != Path.cwd().resolve():
        return [node, str(script)]
    raise providers.ProviderError("Use a native executable or a standard npm CLI installation.")


def _run(provider, cmd, folder, data, deadline, *, login=False):
    # TMPDIR/TEMP may have been redirected into the caller's repository.
    if any((parent / ".git").exists() for parent in Path(folder).resolve().parents):
        raise providers.ProviderError("Choose a temporary directory outside a Git working tree.")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise providers.ProviderError("CLI timed out.", retryable=True)
    # A temporary output file keeps verbose event streams out of memory and
    # the parent terminal. Only the small login check needs stderr (Codex).
    try:
        with tempfile.TemporaryFile(dir=folder) as output:
            result = subprocess.run(
                cmd, cwd=folder, env=_environment(provider), input=data,
                stdout=output, stderr=subprocess.STDOUT if login else subprocess.DEVNULL,
                timeout=remaining, shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode:
                raise providers.ProviderError("CLI failed. Check sign-in, model, quota and client version.")
            output.seek(0)
            raw = output.read(providers.MAX_RESPONSE + 1)
    except subprocess.TimeoutExpired:
        raise providers.ProviderError("CLI timed out.", retryable=True) from None
    except OSError:
        raise providers.ProviderError("Could not run the requested CLI.") from None
    if len(raw) > providers.MAX_RESPONSE:
        raise providers.ProviderError("CLI response exceeds 1 MiB.")
    return raw.decode("utf-8-sig")


def _signed_in(provider, command, folder, deadline):
    status = (["--safe-mode", "--setting-sources", "", "auth", "status", "--json"]
              if provider == "claude-cli" else ["login", "status"])
    raw = _run(provider, command + status, folder, b"", min(deadline, time.monotonic() + 10), login=True)
    if provider == "codex":
        return any(line.strip().lower() == "logged in using chatgpt" for line in raw.splitlines())
    info = json.loads(raw)
    return (info.get("loggedIn") is True and info.get("authMethod") == "claude.ai"
            and info.get("apiProvider", "firstParty") == "firstParty")


def available(provider: str) -> bool:
    """Check only the requested CLI's local login status. No prompt or sign-in flow."""
    if provider not in ("claude-cli", "codex"):
        return False
    try:
        with tempfile.TemporaryDirectory(prefix="council-login-") as folder:
            return _signed_in(provider, _executable(provider), folder, time.monotonic() + 10)
    except (OSError, ValueError, AttributeError, providers.ProviderError):
        return False


def _claude(command, model, prompt, folder, deadline, images):
    cmd = command + ["-p", "--safe-mode", "--setting-sources", "", "--tools", "",
                     "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]
    if model != "default":
        cmd += ["--model", model]
    if images:
        cmd += ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
        event = {"type": "user", "message": {"role": "user",
                 "content": providers._content("claude-cli", prompt, images)}}
        payload = (json.dumps(event, ensure_ascii=False) + "\n").encode()
    else:
        cmd += ["--output-format", "json"]
        payload = prompt.encode()
    raw = _run("claude-cli", cmd, folder, payload, deadline)
    events = [json.loads(line) for line in raw.splitlines() if line.strip()] if images else json.loads(raw)
    if isinstance(events, dict):
        events = [events]
    results = [e for e in events if e.get("type") == "result"]
    if not results or results[-1].get("is_error") or results[-1].get("subtype", "success") != "success":
        raise providers.ProviderError("Claude Code returned an error or incomplete response.")
    return results[-1]["result"]


def _codex(command, model, prompt, folder, deadline, images):
    cmd = command + ["exec", "--ignore-user-config", "--skip-git-repo-check",
                     "--ephemeral", "--sandbox", "read-only", "--json"]
    for feature in ("shell_tool", "unified_exec", "view_image", "image_generation",
                    "apps", "hooks", "memories", "plugins", "multi_agent"):
        cmd += ["--disable", feature]
    for setting in ('web_search="disabled"', "project_doc_max_bytes=0",
                    "skills.include_instructions=false", "skills.bundled.enabled=false"):
        cmd += ["-c", setting]
    if model != "default":
        cmd += ["--model", model]
    for i, (mime, data) in enumerate(images):
        filename = f"image-{i}.{mime.split('/')[1]}"
        (Path(folder) / filename).write_bytes(data)
        cmd += ["--image", filename]
    raw = _run("codex", cmd + ["-"], folder, prompt.encode(), deadline)
    answer = None
    complete = False
    for line in raw.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event["type"] == "turn.failed":
            raise providers.ProviderError("Codex could not finish this request.")
        if event["type"] == "turn.completed":
            complete = True
        if event["type"] == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message" and item.get("phase") in (None, "final_answer"):
                answer = item["text"]
    if not complete or not answer:
        raise providers.ProviderError("Codex returned an incomplete response.")
    return answer


def ask(provider, model, prompt, deadline, images=()):
    """Internal entry point after providers.ask validates the inputs and destination."""
    command = _executable(provider)
    with tempfile.TemporaryDirectory(prefix="council-seat-") as folder:
        if not _signed_in(provider, command, folder, deadline):
            raise providers.ProviderError("Sign in to the selected CLI with a subscription account.")
        client = _claude if provider == "claude-cli" else _codex
        return client(command, model, prompt, folder, deadline, images)
