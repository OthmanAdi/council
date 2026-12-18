#!/usr/bin/env python3
"""Run independent reviewers, follow-ups, debates and rechecks. Preview by default."""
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
    from . import attachments, background, context_pack, dashboard, discussion, panel, providers, reports, tally
else:
    import dashboard
    import providers
    import reports
    import attachments, background, context_pack, discussion, panel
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
    cast = panel.builtin(args.kind)
    if args.roster:
        rows = json.loads(read(args.roster), object_pairs_hook=reports.unique)
        seats = [{k: row[k] for k in ("name", "job", "provider", "model")} for row in rows]
    elif args.model:
        provider, _, model = args.model.partition(":")
        seats = [dict(name=name, job=job, provider=provider, model=model)
                 for name, job in cast.items()]
    else:
        seats, note = panel.subscription(args.host, args.mix, cast)
        if note:
            print(note)
        validate(seats)
        return seats, note
    validate(seats)
    return seats, ""


def report_path(folder, rnd, seat):
    return folder / f"round{rnd}" / (seat["name"] + ".md")


def load_state(folder):
    state = json.loads(read(folder / "run.json"), object_pairs_hook=reports.unique)
    validate(state["seats"])
    if state["round"] not in (1, 2):
        raise ValueError("Invalid run round.")
    return state


def collect(args):
    question = read(args.brief) if args.brief else args.question or ""
    if args.command in ("run", "recheck") and not question.strip():
        raise ValueError("Supply the question or the review brief.")
    return context_pack.collect(args, question)


def prepare(args):
    folder, command = args.folder, args.command
    version = None
    if command == "run":
        if folder.exists():
            raise ValueError("Choose a new private run directory, or resume an existing run.")
        seats, note = roster(args)
        state = dict(round=1, seats=seats, kind=args.kind, fallback=note)
    else:
        version = sha(read(folder / "run.json"))
        state = load_state(folder)
        if command == "recheck":
            discussion.original_reports(folder, state)
            state["round"] = 2
    fresh = command in ("run", "recheck")
    rnd = state["round"]
    if fresh:
        evidence, images, manifest = collect(args)
        state.update(started=now(), brief_sha256=sha(evidence), context=manifest,
                     images=attachments.metadata(attachments.pack(images)))
    else:
        evidence = discussion.checked(folder / f"brief-{rnd}.txt", state["brief_sha256"])
        images = attachments.load(folder, rnd, state.get("images", []))

    plan = dict(state=state, evidence=evidence, version=version, calls=[], question="",
                mode=None, thread=None, extra_context=[])
    if command in ("followup", "debate"):
        question, added, extra = collect(args)
        images += added
        mode = command if command == "debate" or question.strip() or added else "probe"
        selected = state["seats"]
        if args.seat:
            selected = [s for s in selected if s["name"].casefold() == args.seat.casefold()]
            if not selected:
                raise ValueError("No matching reviewer in this panel.")
        if args.after and (not args.seat or mode != "followup"):
            raise ValueError("Continuing a thread needs --seat and a new question.")
        prompts = discussion.make_prompts(folder, state, evidence, mode, question, selected, args.after)
        plan.update(mode=mode, question=question, extra_context=extra, thread=args.after)
        for i, seat in enumerate(state["seats"]):
            if seat["name"] in prompts:
                plan["calls"].append((i, prompts[seat["name"]], None))
    else:
        for i, seat in enumerate(state["seats"]):
            original, ids = "", None
            if rnd == 2:
                first = report_path(folder, 1, seat)
                original = discussion.checked(first, seat["first_sha256"])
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
                discussion.checked(target, seat["report_sha256"])
                continue
            if target.exists():
                raise ValueError("Unrecorded report exists. Inspect it before starting a new run.")
            prompt = reports.prompt(seat["job"], evidence, original, ids, state.get("kind", "code"))
            if not fresh and sha(prompt) != seat["prompt_sha256"] and not args.refresh_prompts:
                raise ValueError("Prompt changed. Inspect --refresh-prompts --show-prompts before resuming.")
            seat.update(prompt_sha256=sha(prompt), status="pending", error="")
            plan["calls"].append((i, prompt, ids))
    plan["images"] = attachments.pack(images)
    return plan


def save_state(folder, state, result=None, snapshot=False):
    save(folder / "run.json", json.dumps(state, ensure_ascii=False, indent=2))
    page = dashboard.render(state, result)
    save(folder / "index.html", page)
    if snapshot:
        save(folder / f"index-{state['round']}.html", page)
        save(folder / f"run-{state['round']}.json", json.dumps(state, ensure_ascii=False, indent=2))


def dispatch(folder, command, plan, options, images, send):
    state, evidence = plan["state"], plan["evidence"]
    rnd = state["round"]
    attempts = folder / f"calls-{rnd}"
    attempts.mkdir(exist_ok=True)
    (folder / f"round{rnd}").mkdir(exist_ok=True)
    if command != "resume":
        save(folder / f"brief-{rnd}.txt", evidence)
        attachments.save(folder, rnd, plan["images"])
    state["active"] = True
    lock = threading.Lock()

    def event(seat, status, **changes):
        with lock:
            seat.update(status=status, **changes)
            print(f"{seat['name']}  {status}  {seat['error']}", flush=True)
            save_state(folder, state)

    def handle(item):
        i, prompt, ids = item
        seat = state["seats"][i]
        name = seat["name"]
        start = time.monotonic()

        def attempt(error=""):
            n = seat["attempts"] + 1
            event(seat, "retrying" if error else "running", attempts=n, error=error, last_call=now())
            save(attempts / f"{name}-{n}.prompt.txt", prompt)
        try:
            schema = reports.schema(ids) if seat["provider"] == "ollama" else None
            answer = send(seat, prompt, images, schema, attempt)
            save(attempts / f"{name}-{seat['attempts']}.answer.txt", answer)
            body = reports.report(answer, name, i, ids)
        except providers.ProviderError as exc:
            error = str(exc)
        except (ValueError, KeyError, TypeError, RecursionError):
            error = "Malformed or incomplete answer. Inspect the saved response."
        else:
            save(report_path(folder, rnd, seat), body)
            changes = {"report_sha256": sha(body)}
            if rnd == 1:
                changes["first_sha256"] = sha(body)
            event(seat, "complete", error="", seconds=round(time.monotonic() - start, 2), **changes)
            return
        event(seat, "failed", error=error, seconds=round(time.monotonic() - start, 2))

    save_state(folder, state)
    print("Live review", folder / "index.html", flush=True)
    with ThreadPoolExecutor(max_workers=options["jobs"]) as pool:
        list(pool.map(handle, plan["calls"]))
    state["active"] = False
    result = tally.build(folder, expected=[s["name"] for s in state["seats"]])
    summary = tally.render(result)
    save(folder / "tally.md", summary)
    save(folder / f"tally-{rnd}.md", summary)
    state["snapshot"] = True
    save_state(folder, state, result, snapshot=True)
    if any(s["status"] == "failed" for s in state["seats"]):
        print("Incomplete. Inspect failed calls and resume only the unfinished seats.")
        return 2
    print("Records complete. Verify evidence." if result["ready"] else "Open findings. See tally.md.")
    return 0 if result["ready"] else 1


def discuss(folder, plan, options, images, send):
    state, mode = plan["state"], plan["mode"]
    seats = state["seats"]
    original = discussion.original_reports(folder, state)
    result = tally.build(folder, expected=[s["name"] for s in seats])
    evidence, question = plan["evidence"], plan["question"]

    def update():
        save_state(folder, state, result)

    def exchange(kind, participants, prompts):
        replies, identity = discussion.exchange(folder, state, kind, question, prompts, participants, images,
                                                options["jobs"], send, save, update, evidence, original)
        plan.setdefault("exchange_ids", []).append(identity)
        return replies

    probes = None
    if options["probe"]:
        prompts = discussion.make_prompts(folder, state, evidence, "probe", "", seats)
        probes = exchange("probe", seats, prompts)
    if mode == "debate" or options["debate"]:
        prompts = discussion.make_prompts(folder, state, evidence, "debate", question, seats, probes=probes)
        exchange("debate", seats, prompts)
    elif mode:
        selected = [seats[i] for i, _, _ in plan["calls"]]
        prompts = {seats[i]["name"]: prompt for i, prompt, _ in plan["calls"]}
        exchange(mode, selected, prompts)


def run_background(payload, job_id):
    """Same execution for inline and detached jobs, using the inputs frozen at launch."""
    folder, command = Path(payload["folder"]), payload["command"]
    options, plan = payload["options"], payload["plan"]
    state = plan["state"]
    validate(state["seats"])
    images = attachments.unpack(plan["images"])
    allowed = options["allowed"]

    def send(seat, prompt, pictures, schema=None, start=None):
        if seat["provider"] not in allowed:
            raise ValueError("Provider not authorized for this job.")
        error = ""
        for n in range(options["retries"] + 1):
            if background.cancelled(job_id):
                raise providers.ProviderError("Job cancelled.")
            if start:
                start(error)
            try:
                reply = providers.ask(seat["provider"], seat["model"], prompt, options["timeout"],
                                      schema=schema, images=pictures)
                if background.cancelled(job_id):
                    raise providers.ProviderError("Job cancelled.")
                return reply
            except providers.ProviderError as exc:
                if not exc.retryable or n == options["retries"]:
                    raise
                error = str(exc)
                time.sleep(1)

    with locked(folder):
        current = folder / "run.json"
        if command == "run":
            if current.exists():
                raise ValueError("Run directory in use.")
        elif sha(read(current)) != plan["version"]:
            raise ValueError("Run changed. Check status and preview again.")
        if job_id:
            state["job_id"] = job_id
        else:
            state.pop("job_id", None)
        if plan["mode"]:
            code = 0
        else:
            code = dispatch(folder, command, plan, options, images, send)
            if code == 2:
                return code
        if plan["mode"] or options["probe"] or options["debate"]:
            discuss(folder, plan, options, images, send)
        if job_id:
            store_result(folder, job_id, plan)
        return code


def store_result(folder, job_id, plan):
    """Keep earlier jobs readable after subsequent follow-ups or a recheck."""
    dest = folder / "results"
    if not re.fullmatch("[0-9a-f]{16}", job_id) or dest.resolve() != folder.resolve() / "results":
        raise ValueError("Invalid job result location.")
    dest.mkdir(mode=0o700, exist_ok=True)
    state = plan["state"]
    parts = []
    if not plan["mode"]:
        parts.append(read(folder / f"tally-{state['round']}.md"))
        for seat in state["seats"]:
            if seat["status"] == "complete":
                parts.append(read(report_path(folder, state["round"], seat)))
    for identity in plan.get("exchange_ids", []):
        record = next(d for d in state["discussions"] if d["id"] == identity)
        parts.append(record["mode"].title() + " · " + identity)
        for name, digest in record["answers"].items():
            if name != "_chair" and name not in {seat["name"] for seat in state["seats"]}:
                raise ValueError("Unexpected reviewer in discussion.")
            path = folder / "discussions" / identity / (name + ".txt")
            title = "Chair" if name == "_chair" else name
            parts.append(title + "\n" + discussion.excerpt(discussion.checked(path, digest), 24000))
    save(dest / f"{job_id}.txt", "\n\n".join(parts))


def execute(args):
    if args.command in ("jobs", "result", "cancel"):
        return background.handle(args)
    if args.command == "status":
        state = load_state(args.folder)
        print(f"Round {state['round']}  {args.folder / 'index.html'}")
        for s in state["seats"]:
            print(s["name"], s["provider"], s["model"], s["status"], s["error"])
        for d in state.get("discussions", []):
            print(d["mode"], d["id"], d["status"])
        return 0
    if not 0 < args.timeout <= 3600:
        raise ValueError("Timeout must be between 1 and 3600 seconds.")
    if args.command == "run" and (args.model or args.roster) and (args.host or args.mix):
        raise ValueError("Choose --host with optional --mix, or supply --model or --roster.")
    plan = prepare(args)
    state = plan["state"]
    seats = state["seats"]
    pin = sha(json.dumps([args.command, plan["evidence"], plan["question"],
                          attachments.metadata(plan["images"]), plan["calls"],
                          [(s["name"], s["provider"], s["model"]) for s in seats],
                          args.probe, args.debate], sort_keys=True))
    print("Input fingerprint", pin)
    if args.expect_inputs and pin != args.expect_inputs:
        raise ValueError("Inputs or recipients changed. Preview the new selection first.")
    if args.debate and len(seats) < 2:
        raise ValueError("Debate needs at least two reviewers.")
    if (args.probe or args.debate) and state["round"] != 1:
        raise ValueError("Discuss the blind reports before rechecking.")
    for item in state.get("context", []) + plan["extra_context"]:
        print(f"{item['kind']}  {item['name']}  {item['bytes']} bytes  sha256 {item['sha256'][:12]}")
    for i, prompt, _ in plan["calls"]:
        seat = seats[i]
        print(f"{seat['name']}  {seat['provider']}:{seat['model']}  "
              f"{len(prompt.encode('utf-8'))} bytes  sha256 {sha(prompt)[:12]}")
        if args.show_prompts:
            print(prompt)
    if args.probe:
        print("After the blind round, each reviewer will be asked to challenge its own answer.")
    if args.debate or args.command == "debate":
        print("Debate shares first reports and any simultaneous probes with all seats. "
              "The first seat's model also receives the rebuttals for synthesis.")
    if args.probe or args.debate:
        print("Extra requests after the blind review depend on the answers and cannot be previewed yet.")
    if not args.execute:
        print("Preview only. Add --execute to run. No model contacted.")
        return 0
    participants = seats if args.debate or args.probe else [seats[i] for i, _, _ in plan["calls"]]
    allowed = panel.destinations(args)
    denied = {s["provider"] for s in participants} - allowed
    if denied:
        raise ValueError("Remote access requires --allow-remote for " + ", ".join(sorted(denied)))
    if args.command == "run":
        args.folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    options = dict(allowed=sorted(allowed), retries=args.retries, jobs=args.jobs, timeout=args.timeout,
                   probe=args.probe, debate=args.debate)
    payload = dict(command=args.command, folder=str(args.folder), plan=plan, options=options)
    if args.background:
        job = background.launch(args.folder, payload)
        print(f"Queued {job}. Use result {job} to retrieve it.")
        return 0
    return run_background(payload, None)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(dest="command", required=True)
    background.add_commands(sub)
    for key in ("run", "recheck", "resume", "status", "debate", "followup"):
        cmd = sub.add_parser(key, allow_abbrev=False)
        cmd.add_argument("folder", type=Path)
        if key == "status":
            continue
        cmd.set_defaults(probe=False, debate=False, seat=None, after=None)
        if key == "run":
            source = cmd.add_mutually_exclusive_group()
            source.add_argument("--model", help="provider:model for all reviewers")
            source.add_argument("--roster", type=Path, help="JSON array of name, job, provider and model")
            cmd.add_argument("--kind", choices=("idea", "code"), default="code")
        cmd.add_argument("--host", choices=list(panel.HOSTS), help="use this signed-in CLI")
        cmd.add_argument("--mix", action="store_true", help="include the other signed-in CLI when available")
        if key in ("run", "resume"):
            cmd.add_argument("--debate", action="store_true", help="rebuttals and synthesis after blind review")
        if key in ("run", "resume", "debate"):
            cmd.add_argument("--probe", action="store_true", help="ask a follow-up on each reviewer's premise")
        if key == "followup":
            cmd.add_argument("--seat", help="ask only this reviewer")
            cmd.add_argument("--after", help="continue this reviewer's previous exchange")
        if key == "resume":
            cmd.add_argument("--refresh-prompts", action="store_true",
                             help="regenerate prompts for unfinished seats after a template update")
        else:
            brief = cmd.add_mutually_exclusive_group(required=key in ("run", "recheck"))
            brief.add_argument("--brief", type=Path, help="UTF-8 evidence to review")
            brief.add_argument("--question", help="inline question, visible to local process listings")
            context_pack.add_arguments(cmd)
        cmd.add_argument("--background", "--async", action="store_true", help="return a tracked job ID")
        cmd.add_argument("--execute", action="store_true", help="contact the selected providers")
        cmd.add_argument("--show-prompts", action="store_true")
        cmd.add_argument("--expect-inputs", help="refuse changes since the matching preview fingerprint")
        cmd.add_argument("--allow-remote", action="append", choices=providers.PROVIDERS, default=[])
        cmd.add_argument("--jobs", type=int, default=3, choices=range(1, 11))
        cmd.add_argument("--timeout", type=int, default=180, help="timeout in seconds")
        cmd.add_argument("--retries", type=int, choices=(0, 1), default=0,
                         help="retry transient transport errors once")
    args = cli.parse_args(argv)
    if hasattr(args, "folder"):
        args.folder = args.folder.absolute()
    try:
        return execute(args)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, providers.ProviderError) as exc:
        print(f"Council stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
