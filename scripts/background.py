"""Private, detached Council jobs. The review plan travels only through stdin."""
from __future__ import annotations

import errno
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone

COMMANDS = {"run", "resume", "recheck", "debate", "followup"}
JOB_ID = re.compile(r"[0-9a-f]{16}")
ACTIVE = {"queued", "running", "cancelling"}
EXIT = {"complete": 0, "open": 1, "failed": 2, "interrupted": 2, "cancelled": 2}
MAX_BYTES = 32 * 1024 * 1024


def _check(path: Path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not directory and info.st_nlink != 1)):
        raise ValueError("Unsafe job path. Use private directories and regular files.")
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError("Job storage must be accessible only to its owner.")
    return info


def _root(create=False):
    root = Path(os.environ.get("COUNCIL_JOB_DIR", "~/.council-jobs")).expanduser()
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("COUNCIL_JOB_DIR must be an absolute private directory.")
    if create:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if create or root.exists():
        _check(root, directory=True)
    return root.resolve()


def _job(job_id):
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise ValueError("Invalid Council job ID.")
    directory = _root() / job_id
    try:
        _check(directory, directory=True)
    except FileNotFoundError:
        raise ValueError("Unknown Council job. Check jobs and COUNCIL_JOB_DIR.") from None
    return directory


def _write(directory, record, status):
    record.update(status=status, updated=time.time())
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
        temp = Path(f.name)
        f.write(json.dumps(record).encode())
    try:
        # A concurrent reader can briefly block replacement on Windows.
        for attempt in range(5):
            try:
                temp.replace(directory / "job.json")
                break
            except PermissionError:
                if os.name != "nt" or attempt == 4:
                    raise
                time.sleep(.025)
    finally:
        temp.unlink(missing_ok=True)


def _read(directory):
    path = directory / "job.json"
    if _check(path).st_size > 256 * 1024:
        raise ValueError("Oversized Council job record.")
    data = json.loads(path.read_bytes())
    if (not isinstance(data, dict) or data.get("id") != directory.name
            or not isinstance(data.get("command"), str) or data["command"] not in COMMANDS
            or not isinstance(data.get("status"), str) or data["status"] not in ACTIVE | EXIT.keys()
            or not all(type(data.get(k)) in (int, float) and 0 <= data[k] <= 253402300799
                       for k in ("created", "updated"))
            or not isinstance(data.get("digest"), str) or not re.fullmatch(r"[a-f0-9]{64}", data["digest"])
            or not isinstance(data.get("folder"), str) or not Path(data["folder"]).is_absolute()):
        raise ValueError("Invalid Council job record.")
    return data


@contextmanager
def _lease(directory):
    """OS file lock released even on a crash. Never signal or trust a PID."""
    path = directory / "lease"
    _check(path)
    with path.open("r+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield False
        else:
            yield True


def cancelled(job_id: str | None) -> bool:
    return job_id is not None and (_job(job_id) / "cancel").exists()


def _status(job_id):
    directory = _job(job_id)
    row = _read(directory)
    # A launcher may still be starting the interpreter before it holds the lease.
    if row["status"] == "running" or (row["status"] == "queued" and time.time() - row["created"] > 60):
        with _lease(directory) as acquired:
            if acquired:
                row = _read(directory)
                if row["status"] in ACTIVE:
                    _write(directory, row, "interrupted")
    if row["status"] in ACTIVE and cancelled(job_id):
        row["status"] = "cancelling"
    return {k: row[k] for k in ("id", "command", "folder", "status", "created", "updated")}


def launch(folder: Path, payload: dict) -> str:
    """Return a short ID after handing off the frozen plan to one child process."""
    if payload.get("command") not in COMMANDS:
        raise ValueError("Invalid background command.")
    content = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    if not 0 < len(content) <= MAX_BYTES:
        raise ValueError("Background plan exceeds 32 MiB. Reduce the evidence pack.")
    root = _root(create=True)
    while True:
        job_id = secrets.token_hex(8)
        directory = root / job_id
        try:
            directory.mkdir(mode=0o700)
            break
        except FileExistsError:
            continue
    (directory / "lease").touch(mode=0o600, exist_ok=False)
    record = dict(id=job_id, folder=str(folder.absolute()), command=payload["command"],
                  created=time.time(), digest=hashlib.sha256(content).hexdigest())
    _write(directory, record, "queued")
    options = {"start_new_session": True}
    if os.name == "nt":
        options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    try:
        child = subprocess.Popen(
            [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--worker", job_id],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={**os.environ, "COUNCIL_JOB_DIR": str(root)}, **options)
        # Reap the child in long-running hosts without tying it to this process.
        threading.Thread(target=child.wait, daemon=True).start()
        with child.stdin:
            child.stdin.write(content)
    except OSError:
        _write(directory, record, "failed")
        raise ValueError(f"Could not launch Council job {job_id}.") from None
    return job_id


def _worker(job_id):
    directory = _job(job_id)
    with _lease(directory) as acquired:
        if not acquired:
            return 2
        record = _read(directory)
        if record["status"] != "queued":
            return 2
        _write(directory, record, "running")
        status = "failed"
        try:
            content = sys.stdin.buffer.read(MAX_BYTES + 1)
            if hashlib.sha256(content).hexdigest() != record["digest"]:
                raise ValueError("Incomplete job transfer.")
            if not cancelled(job_id):
                # Isolated Python deliberately excludes the launch cwd from imports.
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import council
                code = council.run_background(json.loads(content), job_id)
                status = {0: "complete", 1: "open"}.get(code, "failed")
        except (KeyboardInterrupt, SystemExit):
            status = "interrupted"
        except Exception:
            # Callback errors can contain prompts or secrets. Store only the state.
            status = "failed"
        if cancelled(job_id):
            status = "cancelled"
        _write(directory, record, status)
        return EXIT[status]


def add_commands(subparsers):
    for name in ("jobs", "result", "cancel"):
        sub = subparsers.add_parser(name, allow_abbrev=False)
        if name != "jobs":
            sub.add_argument("job_id", metavar="JOB_ID")
        if name == "result":
            sub.add_argument("--wait", type=float, default=0, metavar="SECONDS",
                             help="wait up to this many seconds for completion")
            sub.add_argument("--show", action="store_true", help="include the recorded outcome for this job")
        sub.add_argument("--json", action="store_true")


def handle(args) -> int:
    if args.command == "jobs":
        rows = []
        root = _root()
        for path in root.iterdir() if root.is_dir() else ():
            if JOB_ID.fullmatch(path.name):
                try:
                    rows.append(_status(path.name))
                except (OSError, ValueError, RecursionError):
                    print(f"Skipped unreadable job {path.name}.", file=sys.stderr)
        rows.sort(key=lambda r: r["created"], reverse=True)
    else:
        row = _status(args.job_id)
        if args.command == "cancel" and row["status"] in ACTIVE:
            try:
                (_job(args.job_id) / "cancel").touch(mode=0o600, exist_ok=False)
            except FileExistsError:
                pass
            row = _status(args.job_id)
        elif args.command == "result":
            if not 0 <= args.wait <= 86400:
                raise ValueError("Wait must be between zero and 86400 seconds.")
            deadline = time.monotonic() + args.wait
            while row["status"] in ACTIVE and time.monotonic() < deadline:
                time.sleep(max(0, min(0.25, deadline - time.monotonic())))
                row = _status(args.job_id)
        if args.command == "result" and args.show and row["status"] in ("open", "complete"):
            root = Path(row["folder"]).resolve()
            receipt = root / "results" / (args.job_id + ".txt")
            if receipt.resolve() != receipt or not receipt.is_file() or receipt.stat().st_size > 2**21:
                raise ValueError("No readable result for that job. Open the dashboard instead.")
            # Do not let control codes in a response affect a terminal.
            row["result"] = "".join(c for c in receipt.read_text(encoding="utf-8")
                                    if c.isprintable() or c in "\n\t")
        rows = [row]
    if args.json:
        print(json.dumps(rows if args.command == "jobs" else rows[0], indent=2))
    else:
        if not rows:
            print("No Council jobs recorded.")
        for row in rows:
            when = datetime.fromtimestamp(row["created"], timezone.utc).isoformat(timespec="seconds")
            folder = "".join(c if c.isprintable() else "?" for c in row["folder"])
            print(row["id"], row["status"], row["command"], when, folder)
            if args.command != "jobs":
                print("Dashboard", Path(folder) / "index.html")
                if "result" in row:
                    print(row["result"])
                if row["status"] == "cancelling":
                    print("Cancellation requested. Active calls may still finish and incur charges.")
                if row["status"] in {"interrupted", "failed"}:
                    print("Inspect the run folder. Resume unfinished work or start a fresh run.")
    return EXIT.get(rows[0]["status"], 3) if args.command == "result" else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "--worker":
        sys.exit("Use council.py to launch or manage a job.")
    sys.exit(_worker(sys.argv[2]))
