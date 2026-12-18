#!/usr/bin/env python3
"""Opt-in local pre-commit check. See references/review-gate.md for sign-off."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if __package__:
    from . import tally
else:
    import tally


def git(*args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args, "--", ":/"],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )


def staged() -> tuple[str, int, bool]:
    """Bind the entire index without writing a tree or refreshing the index."""
    entries = git("ls-files", "--stage", "--full-name", "-z")
    if any(entry and not entry.partition(b"\t")[0].endswith(b" 0") for entry in entries.split(b"\0")):
        raise ValueError("Resolve all index conflicts before review.")
    stats = git("diff", "--cached", "--numstat", "-z", "--no-renames", "--no-relative",
                "--no-ext-diff", "--no-textconv", "--ignore-submodules=none")
    lines = 0
    special = False
    for row in stats.split(b"\0"):
        if row:
            added, removed, _ = row.split(b"\t", 2)
            if added == b"-" or added == removed == b"0":
                special = True  # Binary, empty file or mode-only change.
            else:
                lines += int(added) + int(removed)
    return hashlib.sha256(entries + b"\0" + stats).hexdigest(), lines, special


def reports(folder: Path) -> str:
    """Bind the reports, provider briefs and optional local evidence to the sign-off."""
    files = tally.report_files(folder)
    if not files:
        raise ValueError("No reports. Run Named Council on the staged changes.")
    for name in ("brief-1.txt", "brief-2.txt", "BRIEF.md", "BRIEF-ROUND2.md"):
        if (folder / name).exists():
            files.append(folder / name)
    evidence = folder / "evidence"
    if evidence.exists():
        if evidence.resolve() != folder.resolve() / "evidence":
            raise ValueError("Keep the evidence folder inside this run.")
        files.extend(p for p in evidence.rglob("*") if not p.is_dir())
    manifest = []
    for path in sorted(files):
        relative = path.relative_to(folder)
        if not path.is_file() or path.resolve() != folder.resolve() / relative:
            raise ValueError("Use regular files inside the review folder.")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        manifest.append((relative.as_posix(), digest.hexdigest()))
    return hashlib.sha256(json.dumps(manifest).encode()).hexdigest()


def save(path: Path, content: str) -> None:
    fp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(fp.name)
    try:
        with fp:
            fp.write(content.encode())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def review(args: argparse.Namespace) -> None:
    signing = args.command == "sign"
    receipt = args.run / "review-receipt.json"
    digest, lines, special = staged()
    if not lines and not special:
        if signing:
            raise ValueError("Nothing staged to sign.")
        print("No staged changes.")
        return
    token = digest[:16]
    print(f"Staged review ID {token}", flush=True)
    if signing:
        if args.confirm_reviewed != token:
            raise ValueError("Review ID mismatch. Recheck the staged changes before signing.")
    elif not receipt.exists():
        if lines < args.min_lines and not special:
            print(f"{lines} lines changed, below the {args.min_lines}-line review threshold.")
            return
        raise ValueError("Run Named Council on the staged changes. After review, sign this ID.")

    before = reports(args.run)
    result = tally.build(args.run, expected=args.expect)
    if not result["ready"]:
        raise ValueError("Review incomplete. " + " ".join(result["issues"]))
    if before != reports(args.run) or digest != staged()[0]:
        raise ValueError("Reports or index changed during review. Check again.")

    record = {"version": 1, "staged": digest, "reports": before, "expected": sorted(args.expect)}
    if signing:
        save(receipt, json.dumps(record, indent=2) + "\n")
        print(f"Signed {token}. Saved {receipt}")
    elif json.loads(receipt.read_text(encoding="utf-8")) != record:
        raise ValueError("Stale receipt. Recheck the staged changes, seat list and reports.")
    else:
        print("Review receipt and strict tally match.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["check", "sign"])
    parser.add_argument("run", type=Path, help="Local council report folder")
    parser.add_argument("--expect", action="append", required=True, help="Required seat, repeatable")
    parser.add_argument("--min-lines", type=int, default=50, help="Trigger at this many changed lines")
    parser.add_argument("--confirm-reviewed", metavar="ID", help="I checked these reports against this staged ID")
    args = parser.parse_args()
    if args.min_lines < 1:
        parser.error("--min-lines must be positive")
    if len(set(args.expect)) != len(args.expect) or any(not seat.strip() for seat in args.expect):
        parser.error("Use distinct non-empty seat names")
    if (args.command == "sign") != (args.confirm_reviewed is not None):
        parser.error("Only sign requires --confirm-reviewed ID")
    try:
        review(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Named Council blocked the commit. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
