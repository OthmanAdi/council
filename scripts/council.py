#!/usr/bin/env python3
"""Run blind, evidence-only text seats. No provider is contacted without --execute."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time

if __package__:
    from . import dashboard, providers, reports, review, tally
else:
    import dashboard
    import providers
    import reports
    import review
    import tally


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                                     encoding="utf-8", newline="\n") as f:
        temp = Path(f.name)
        try:
            f.write(text)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read(path):
    if path.stat().st_size > 2**20:
        raise ValueError(f"{path.name} exceeds 1 MiB.")
    return path.read_text(encoding="utf-8-sig")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def locked(folder):
    """The OS releases the lock on exit, including a crashed process."""
    with (folder / ".running").open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Run locked. Check the existing process before resuming.") from None
        yield


def validate(seats):
    if not isinstance(seats, list) or not 1 <= len(seats) <= 10:
        raise ValueError("Use 1 to 10 seats.")
    names = set()
    for seat in seats:
        name = seat["name"]
        if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", name)
                or re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", name, re.I)
                or name.lower() in names):
            raise ValueError("Use unique, filename-safe seat names (letters, digits, underscore).")
        names.add(name.lower())
        if (not isinstance(seat["job"], str) or not seat["job"].strip() or len(seat["job"]) > 4000
                or seat["provider"] not in providers.PROVIDERS
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,199}", seat["model"])):
            raise ValueError(f"Check job, provider and model for {name}.")


def roster(args):
    if args.roster:
        rows = json.loads(read(args.roster), object_pairs_hook=reports.unique)
        seats = [{k: row[k] for k in ("name", "job", "provider", "model")} for row in rows]
    else:
        provider, _, model = args.model.partition(":")
        seats = [dict(name=name, job=job, provider=provider, model=model)
                 for name, job in review.CAST.items()]
    validate(seats)
    return seats


def report_path(folder, rnd, seat):
    return folder / f"round{rnd}" / (seat["name"] + ".md")


def load_state(folder):
    state = json.loads(read(folder / "run.json"), object_pairs_hook=reports.unique)
    validate(state["seats"])
    if state["round"] not in (1, 2):
        raise ValueError("Invalid run round.")
    return state


def prepare(args):
    folder = args.folder
    if args.command == "run":
        if folder.exists():
            raise ValueError("Choose a new private run directory, or resume an existing run.")
        state = dict(round=1, seats=roster(args))
    else:
        state = load_state(folder)
        if args.command == "recheck":
            if state["round"] != 1 or any(s["status"] != "complete" for s in state["seats"]):
                raise ValueError("Recheck needs a completed first round. Resume missing seats first.")
            state["round"] = 2
    fresh = args.command != "resume"
    rnd = state["round"]
    path = folder / f"brief-{rnd}.txt"
    evidence = read(args.brief if fresh else path)
    if not evidence.strip():
        raise ValueError("Supply the actual text or evidence in the brief.")
    if fresh:
        state.update(started=now(), brief_sha256=sha(evidence))
    elif sha(evidence) != state["brief_sha256"]:
        raise ValueError("Brief changed. Start a new run.")
    pending = []
    for i, seat in enumerate(state["seats"]):
        original, ids = "", None
        if rnd == 2:
            first = report_path(folder, 1, seat)
            original = read(first)
            if sha(original) != seat["first_sha256"]:
                raise ValueError("First report changed. Start a new run.")
            old = tally.parse_file(first)
            if not old or old["issues"] or old["seat"] != seat["name"]:
                raise ValueError("Invalid original report.")
            ids = old["findings"]
        if fresh:
            seat.update(status="pending", attempts=0, seconds=0, error="")
        if rnd == 2 and not ids:
            seat["status"] = "skipped"
            continue
        target = report_path(folder, rnd, seat)
        if seat["status"] == "complete":
            if sha(read(target)) != seat["report_sha256"]:
                raise ValueError("A completed report changed. Start a new run.")
            continue
        if target.exists():
            raise ValueError("Unrecorded report exists. Inspect it before starting a new run.")
        prompt = reports.prompt(seat["job"], evidence, original, ids)
        if not fresh and sha(prompt) != seat["prompt_sha256"] and not args.refresh_prompts:
            raise ValueError("Prompt changed. Inspect --refresh-prompts --show-prompts before resuming.")
        seat.update(prompt_sha256=sha(prompt), status="pending", error="")
        pending.append((i, seat, prompt, ids))
    return state, evidence, pending


def dispatch(args, state, evidence, pending):
    folder = args.folder
    rnd = state["round"]
    attempts = folder / f"calls-{rnd}"
    attempts.mkdir(exist_ok=True)
    (folder / f"round{rnd}").mkdir(exist_ok=True)
    if args.command != "resume":
        save(folder / f"brief-{rnd}.txt", evidence)
    state["active"] = True
    lock = threading.Lock()

    def refresh(result=None):
        save(folder / "run.json", json.dumps(state, ensure_ascii=False, indent=2))
        page = dashboard.render(state, result)
        save(folder / "index.html", page)
        if result is not None:
            save(folder / f"index-{rnd}.html", page)

    def event(seat, status, **changes):
        with lock:
            seat.update(status=status, **changes)
            print(f"{seat['name']}  {status}  {seat['error']}", flush=True)
            refresh()

    def handle(item):
        i, seat, prompt, ids = item
        name = seat["name"]
        start = time.monotonic()
        for attempt in range(args.retries + 1):
            n = seat["attempts"] + 1
            base = attempts / f"{name}-{n}"
            event(seat, "running", attempts=n, error="", last_call=now())
            save(base.with_suffix(".prompt.txt"), prompt)
            try:
                answer = providers.ask(seat["provider"], seat["model"], prompt, args.timeout,
                                       schema=reports.schema(ids) if seat["provider"] == "ollama" else None)
                save(base.with_suffix(".answer.txt"), answer)
                body = reports.report(answer, name, i, ids)
            except providers.ProviderError as exc:
                if exc.retryable and attempt < args.retries:
                    event(seat, "retrying", error=str(exc))
                    time.sleep(1)
                    continue
                error = str(exc)
            except (ValueError, KeyError, TypeError, RecursionError):
                error = "Malformed or incomplete answer. Inspect the saved response."
            else:
                save(report_path(folder, rnd, seat), body)
                changes = {"report_sha256": sha(body)}
                if rnd == 1:
                    changes["first_sha256"] = sha(body)
                event(seat, "complete", seconds=round(time.monotonic() - start, 2), **changes)
                return
            event(seat, "failed", error=error, seconds=round(time.monotonic() - start, 2))
            return

    refresh()
    print("Live review", folder / "index.html", flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(handle, pending))
    state["active"] = False
    result = tally.build(folder, expected=[s["name"] for s in state["seats"]])
    summary = tally.render(result)
    save(folder / "tally.md", summary)
    save(folder / f"tally-{rnd}.md", summary)
    state["snapshot"] = True
    refresh(result)
    save(folder / f"run-{rnd}.json", json.dumps(state, ensure_ascii=False, indent=2))
    if any(s["status"] == "failed" for s in state["seats"]):
        print("Incomplete. Inspect failed calls and resume only the unfinished seats.")
        return 2
    print("Records complete. Verify evidence." if result["ready"] else "Open findings. See tally.md.")
    return 0 if result["ready"] else 1


def execute(args):
    if args.command == "status":
        state = load_state(args.folder)
        print(f"Round {state['round']}  {args.folder / 'index.html'}")
        for s in state["seats"]:
            print(s["name"], s["provider"], s["model"], s["status"], s["error"])
        return 0
    state, evidence, pending = prepare(args)
    for _, seat, prompt, _ in pending:
        print(f"{seat['name']}  {seat['provider']}:{seat['model']}  "
              f"{len(prompt.encode('utf-8'))} bytes  sha256 {sha(prompt)[:12]}")
        if args.show_prompts:
            print(prompt)
    if not args.execute:
        print("Preview only. Add --execute to run. No model contacted.")
        return 0
    denied = {s["provider"] for _, s, _, _ in pending} - {"ollama", *args.allow_remote}
    if denied:
        raise ValueError("Remote access requires --allow-remote for " + ", ".join(sorted(denied)))
    if args.command == "run":
        args.folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    with locked(args.folder):
        if args.command != "run":
            # Never send stale work if another invocation finished during preview.
            current = prepare(args)
            if current[2] != pending:
                raise ValueError("Run changed. Check status and preview again.")
        return dispatch(args, state, evidence, pending)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for key in ("run", "recheck", "resume", "status"):
        cmd = sub.add_parser(key, allow_abbrev=False)
        cmd.add_argument("folder", type=Path)
        if key == "status":
            continue
        if key == "run":
            source = cmd.add_mutually_exclusive_group(required=True)
            source.add_argument("--model", help="provider:model for the three code reviewers")
            source.add_argument("--roster", type=Path, help="JSON array of name, job, provider and model")
        if key != "resume":
            cmd.add_argument("--brief", type=Path, required=True, help="UTF-8 evidence to review")
        else:
            cmd.add_argument("--refresh-prompts", action="store_true",
                             help="regenerate prompts for unfinished seats after a template update")
        cmd.add_argument("--execute", action="store_true", help="contact the selected providers")
        cmd.add_argument("--show-prompts", action="store_true")
        cmd.add_argument("--allow-remote", action="append", choices=providers.PROVIDERS, default=[])
        cmd.add_argument("--jobs", type=int, default=3, choices=range(1, 11))
        cmd.add_argument("--timeout", type=int, default=180, help="socket timeout in seconds")
        cmd.add_argument("--retries", type=int, choices=(0, 1), default=0,
                         help="retry transient transport errors once")
    args = cli.parse_args(argv)
    args.folder = args.folder.absolute()
    try:
        return execute(args)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(f"Council stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
