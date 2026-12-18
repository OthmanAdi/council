"""Select optional subscription seats without changing the native host path."""
from __future__ import annotations

import os

if __package__:
    from . import cli_clients, review
else:
    import cli_clients
    import review

HOSTS = {"claude": "claude-cli", "codex": "codex"}
CLI = frozenset(HOSTS.values())


def active_host(requested):
    if requested:
        return HOSTS[requested]
    candidates = []
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        candidates.append("claude-cli")
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID"):
        candidates.append("codex")
    if len(candidates) != 1:
        raise ValueError("Name the active host with --host claude or --host codex.")
    return candidates[0]


def subscription(requested, mix, cast):
    home = active_host(requested)
    guest = "codex" if home == "claude-cli" else "claude-cli"
    if not cli_clients.available(home):
        raise ValueError(f"{home} is unavailable. Use the current host's native reviewers "
                         "or select a signed-in CLI with --host.")
    note = ""
    if mix and not cli_clients.available(guest):
        note = f"{guest} unavailable. Using {home} for all reviewers."
        mix = False
    seats = [dict(name=name, job=job, provider=guest if mix and i % 2 else home, model="default")
             for i, (name, job) in enumerate(cast.items())]
    return seats, note


def destinations(args):
    """Only explicit flags on this invocation count as permission."""
    allowed = {"ollama", *args.allow_remote}
    if args.host or args.mix:
        allowed.update(CLI if args.mix else [HOSTS[args.host]])
    return allowed


def builtin(kind):
    return review.IDEAS if kind == "idea" else review.CAST
