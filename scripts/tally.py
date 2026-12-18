#!/usr/bin/env python3
"""Tally a council from its seat reports. Arithmetic only, no judgement.

Every seat report ends with one fenced block like this (see references/briefs.md):

    ```council
    seat: Tomás
    round: 1
    scores: real=6, physical=5, light=4, touch=5, keep_using=5
    position: B
    confidence: 70
    evidence: B
    counts: blocker=0, should-fix=2, nit=1
    findings: TM-01=should-fix, TM-02=should-fix, TM-03=nit
    ```

Use --strict --expect NAME for review checks. Every original ID needs a
round 2 resolution and a proof.ID line. The lead must verify each claim.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import pathlib
import re
import statistics
import sys

BLOCK = re.compile(r"^`{3,}[ \t]*council[ \t]*\n(.*?)^`{3,}[ \t]*$", re.S | re.I | re.M)
RESOLVED = ("fixed", "refuted")
STATUSES = (*RESOLVED, "better", "unchanged", "worse")
SEVERITIES = ("blocker", "should-fix", "nit")
FINDING_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-[0-9]+\b")
HEADING_ID = re.compile(r"^(?:[^\w\n]|_)*(?:\d+[.)](?:[^\w\n]|_)+)?(" + FINDING_ID.pattern + ")", re.M)
ROUND_DIR = re.compile(r"round[\s_-]?([0-9]+)", re.I)
PLACEHOLDERS = {"none", "n/a", "na", "todo", "tbd", "fixed", "unknown", "unverified",
                "no evidence", "pending", "not verified", "done", "passed", "ok"}


def pairs(text: str, issues: list[str] | None = None) -> dict[str, str]:
    """'a=1, b = two' -> {'a': '1', 'b': 'two'}"""
    out: dict[str, str] = {}
    for part in re.split(r"[,;]", text):
        key, _, value = part.partition("=")
        key = key.strip().lower()
        if issues is not None and (not key or not value.strip() or key in out):
            issues.append(f"Malformed or repeated entry {part!r}.")
        if key:
            out[key] = value.strip()
    return out


def number(value: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", value or "")
    return float(match.group()) if match else None


def parse_file(path: pathlib.Path) -> dict | None:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    blocks = list(BLOCK.finditer(text))
    if not blocks:
        return None
    issues: list[str] = []
    if len(blocks) != 1 or text[blocks[-1].end():].strip():
        issues.append("Expected one council block at the end of the report.")
    fields: dict[str, str] = {}
    for line in blocks[-1].group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        key = key.strip().lower().replace(" ", "_")
        if not key or not separator or key in fields:
            issues.append(f"Malformed or repeated field {key!r}.")
        if key == "findings" and key in fields:
            value = fields[key] + "," + value
        fields[key] = value.strip()
    if not fields.get("seat") or "<" in fields["seat"]:
        issues.append("Missing seat name.")
    hint = ROUND_DIR.fullmatch(path.parent.name)
    rnd = fields.get("round")
    if rnd not in ("1", "2") or (hint and hint[1] != rnd):
        issues.append("Missing, invalid or misplaced round number.")
        rnd = "2" if hint and hint[1] == "2" else "1"
    body = text[:blocks[-1].start()]
    if re.search(r"(?im)^[ \t#*_>\[-]*(?:status:\s*)?PARTIAL\b", body) or fields.get("status", "complete").lower() != "complete":
        issues.append("Incomplete seat report.")
    ledger = fields.get("findings", "")
    findings = {}
    if not ledger:
        issues.append("Missing findings list. Record each ID or explicitly write findings: none.")
    elif ledger.lower() != "none":
        findings = {k.upper(): v.lower() for k, v in pairs(ledger, issues).items()}
    for fid, value in findings.items():
        if not FINDING_ID.fullmatch(fid) or (rnd == "1" and value not in SEVERITIES):
            issues.append(f"Invalid finding {fid}={value}.")
    if rnd == "1":
        # Older reports put IDs in prose alone. Recover them for follow-up,
        # but do not infer a complete inventory from unstructured text.
        # With an explicit ledger, ignore inline references such as UTF-8.
        for fid in (HEADING_ID if ledger else FINDING_ID).findall(body):
            if fid not in findings:
                issues.append(f"{fid} occurs in the report but has no declared severity.")
                findings[fid] = "unknown"
    counts = {}
    if "counts" in fields:
        for key, raw in pairs(fields["counts"], issues).items():
            if key not in SEVERITIES or not re.fullmatch(r"[0-9]{1,9}", raw):
                issues.append(f"Invalid count {key}={raw}.")
            else:
                counts[key] = int(raw)
        if rnd == "1" and Counter(findings.values()) != {k: v for k, v in counts.items() if v}:
            issues.append("Severity counts differ from the declared findings.")
        if rnd == "2" and any(counts.values()):
            issues.append("Round 2 still reports findings by severity.")
    proofs = {k[6:].upper(): v for k, v in fields.items() if k.startswith("proof.")}
    if proofs and (rnd == "1" or proofs.keys() - findings.keys()):
        issues.append("A proof has no matching round 2 entry.")
    scores = {k.lower(): number(v) for k, v in pairs(fields.get("scores", "")).items()}
    return {
        "seat": fields.get("seat") or path.stem,
        "round": int(rnd),
        "file": str(path),
        "scores": {k: v for k, v in scores.items() if v is not None},
        "position": fields.get("position", ""),
        "confidence": number(fields.get("confidence", "")),
        "evidence": fields.get("evidence", "").upper()[:1],
        "counts": counts, "findings": findings, "proofs": proofs, "issues": issues,
        "changed_because": fields.get("changed_because", ""),
    }


def fmt(value: float | None) -> str:
    if value is None:
        return "-"
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


NOT_REPORTS = ("brief", "prompts", "plan", "verdict", "tally", "readme", "runlog")


def report_files(folder: pathlib.Path) -> list[pathlib.Path]:
    """Prefer report folders. Files like evidence/round2/index.md are not seats."""
    rounds = [d for d in folder.iterdir() if d.is_dir() and ROUND_DIR.fullmatch(d.name)]
    files = sorted(p for d in rounds for p in d.glob("*.md"))
    return files or sorted(p for p in folder.glob("*.md") if not p.name.lower().startswith(NOT_REPORTS))


def reconcile(by: dict, issues: list[str]) -> list[dict]:
    """Only one unambiguous original, status and observation can close an ID."""
    owners = Counter(fid for per in by.values() for fid in per.get(1, {}).get("findings", {}))
    rows = []
    for seat, per in by.items():
        original = per.get(1, {}).get("findings", {})
        returned = per.get(2, {}).get("findings", {})
        proofs = per.get(2, {}).get("proofs", {})
        errors = [error for report in per.values() for error in report["issues"]]
        if 1 not in per:
            errors.append("No round 1 report.")
        issues.extend(f"{seat}: {error}" for error in errors)
        if not original and not returned:
            continue
        row = dict.fromkeys(STATUSES, 0)
        open_ids, unreadable, closed = [], [], {}
        for fid in {**original, **returned}:
            status = returned.get(fid)
            proof = proofs.get(fid, "")
            if fid not in original:
                reason = "no matching round 1 finding"
            elif owners[fid] > 1:
                reason = "ID shared by multiple seats"
            elif status is None:
                reason = "missing recheck"
            elif status not in STATUSES:
                reason = f"unknown status {status!r}"
                unreadable.append(f"{fid}={status}")
            elif status not in RESOLVED:
                row[status] += 1
                reason = status
            elif not re.search(r"\w", proof) or proof.lower() in PLACEHOLDERS or re.fullmatch(r"<[^>]*>", proof):
                reason = "missing proof"
            elif errors:
                reason = "invalid report"
            else:
                row[status] += 1
                closed[fid] = proof
                continue
            open_ids.append(fid)
            issues.append(f"{seat}: {fid} remains open ({reason}).")
        rows.append({"seat": seat, **row, "still_open": open_ids, "unreadable": unreadable, "proofs": closed,
                     "resolutions": {fid: returned[fid] for fid in closed}})
    return rows


def build(folder: pathlib.Path, expected=()) -> dict:
    issues: list[str] = []
    names: dict[str, str] = {}
    by: dict[str, dict[int, dict]] = {}
    for path in report_files(folder):
        r = parse_file(path)
        if r is None:
            issues.append(f"{path.name}: unreadable report or missing council block.")
            continue
        seat = names.setdefault(r["seat"].casefold(), r["seat"])
        per = by.setdefault(seat, {})
        if r["round"] in per:
            # Preserve the union for follow-up. Neither duplicate can clear an ID.
            previous = per[r["round"]]
            previous["issues"].append(f"Duplicate round {r['round']} reports.")
            previous["findings"].update(r["findings"])
        else:
            per[r["round"]] = r
    if not by:
        issues.append("No seat reports found.")
    seen = set()
    for name in expected:
        key = name.strip().casefold()
        if key in seen:
            issues.append(f"Repeated expected seat {name!r}.")
        elif not key or key not in names:
            issues.append(f"Missing expected seat {name!r}.")
        seen.add(key)
    reports = [r for per in by.values() for r in per.values()]
    rounds = sorted({r["round"] for r in reports})
    flags: list[str] = []
    first, last = (rounds[0], rounds[-1]) if rounds else (1, 1)

    axes: list[str] = []
    for r in reports:
        for axis in r["scores"]:
            if axis not in axes:
                axes.append(axis)

    score_rows = []
    for seat, per in by.items():
        row = {"seat": seat, "axes": {}}
        for axis in axes:
            a = per.get(first, {}).get("scores", {}).get(axis)
            b = per.get(last, {}).get("scores", {}).get(axis) if last != first else None
            row["axes"][axis] = {"first": a, "last": b}
            if a is not None and b is not None and b < a:
                flags.append(f"{seat}: {axis} went down ({fmt(a)} to {fmt(b)}). Read that seat's reason before reporting progress.")
        score_rows.append(row)

    # With two rounds, compare medians only across seats that answered both,
    # otherwise a seat that did not return would shift the number on its own.
    medians = {}
    for axis in axes:
        col_first = [per[first]["scores"][axis] for per in by.values() if first in per and axis in per[first]["scores"]]
        both = [per for per in by.values() if first in per and last in per and axis in per[first]["scores"] and axis in per[last]["scores"]]
        paired = last != first and bool(both)
        medians[axis] = {
            "first": statistics.median([p[first]["scores"][axis] for p in both]) if paired else (statistics.median(col_first) if col_first else None),
            "last": statistics.median([p[last]["scores"][axis] for p in both]) if paired else None,
            "spread_first": (max(col_first) - min(col_first)) if len(col_first) > 1 else None,
        }
    spreads = [m["spread_first"] for m in medians.values() if m["spread_first"] is not None]
    if axes and spreads and len(by) >= 3 and max(spreads) <= 1:
        flags.append("Round 1 scores sit within one point on every axis. Agreement between seats on one model is weak evidence: check that the seats really did different jobs.")

    if last != first:
        missing = [seat for seat, per in by.items() if first in per and last not in per]
        if missing:
            flags.append("No round " + str(last) + " report from: " + ", ".join(missing) + ". Their round 1 scores are not comparable progress.")

    recheck = reconcile(by, issues)
    for row in recheck:
        if row["worse"]:
            flags.append(f"{row['seat']}: {row['worse']} finding(s) got worse after the fixes.")

    positions = {}
    for rnd in rounds:
        votes: dict[str, dict] = {}
        for seat, per in by.items():
            r = per.get(rnd)
            if r and r["position"]:
                v = votes.setdefault(r["position"], {"seats": [], "confidence": 0.0})
                v["seats"].append(seat)
                v["confidence"] += r["confidence"] or 0
        if votes:
            positions[rnd] = votes
    flips = []
    if last != first and first in positions:
        ranked = sorted(positions[first].items(), key=lambda kv: -len(kv[1]["seats"]))
        majority = ranked[0][0] if ranked else ""
        for seat, per in by.items():
            a = per.get(first, {}).get("position", "")
            b = per.get(last, {}).get("position", "")
            if a and b and a != b:
                reason = per[last].get("changed_because", "")
                has_reason = bool(reason) and reason.lower() not in ("none", "n/a", "-")
                flips.append({"seat": seat, "from": a, "to": b, "reason": reason, "toward_first_majority": b == majority, "has_reason": has_reason})
        bare = [f for f in flips if not f["has_reason"]]
        if bare:
            flags.append("Changed position without a stated new argument: " + ", ".join(f["seat"] for f in bare) + ". Treat these as following the room and weigh the round 1 positions instead.")
        if flips and all(f["toward_first_majority"] for f in flips) and len(flips) > 1:
            flags.append("Every change of position moved toward the round 1 majority. That pattern looks like conformity, so compare with the blind round 1 positions before trusting the final count.")
    if first in positions and len(positions[first]) == 1 and len(by) >= 3:
        flags.append("Round 1 positions are unanimous. Make sure the dissenting seat argued the best alternative at full strength before calling this settled.")

    counts: dict[str, int] = {}
    for per in by.values():
        r = per.get(last) or per.get(first) or {}
        for key, value in (r.get("counts") or {}).items():
            counts[key] = counts.get(key, 0) + value

    return {
        "folder": str(folder), "rounds": rounds, "seats": list(by), "axes": axes,
        "scores": score_rows, "medians": medians, "recheck": recheck,
        "positions": {str(k): v for k, v in positions.items()}, "flips": flips,
        "counts": counts, "flags": flags + issues,
        "ready": not issues, "issues": issues,
    }


def render(t: dict) -> str:
    out: list[str] = [f"# Council tally", "", f"Folder: {t['folder']}", f"Seats with a council block: {len(t['seats'])}. Rounds found: {', '.join(map(str, t['rounds'])) or 'none'}.", ""]
    if t["ready"]:
        out += ["**Review records complete.** The lead still needs to check the evidence.", ""]
    else:
        out += ["**Review records incomplete.** See the flags below.", ""]
    if not t["seats"]:
        out.append("No report with a ```council block was found. Ask each seat to end its report with one (see references/briefs.md).")
    two = len(t["rounds"]) > 1
    if t["axes"]:
        out += ["## Scores" + (" (first round, then last round)" if two else ""), "", "| Seat | " + " | ".join(t["axes"]) + " |", "|---|" + "---|" * len(t["axes"])]
        for row in t["scores"]:
            cells = []
            for axis in t["axes"]:
                a, b = row["axes"][axis]["first"], row["axes"][axis]["last"]
                if two and a is not None and b is not None:
                    delta = b - a
                    change = "=" if delta == 0 else (f"{delta:+.0f}" if float(delta).is_integer() else f"{delta:+.1f}")
                    cells.append(f"{fmt(a)} → {fmt(b)} ({change})")
                elif two and b is not None:
                    cells.append(f"- → {fmt(b)}")
                else:
                    cells.append(fmt(a))
            out.append(f"| {row['seat']} | " + " | ".join(cells) + " |")
        med = []
        for axis in t["axes"]:
            m = t["medians"][axis]
            med.append(f"{fmt(m['first'])} → {fmt(m['last'])}" if two and m["last"] is not None else fmt(m["first"]))
        out += ["| **median" + (", seats in both rounds" if two else "") + "** | " + " | ".join(med) + " |", ""]
    if t["recheck"]:
        out += ["## Re-check of round 1 findings", "", "| Seat | fixed | refuted | better | unchanged | worse | still open |", "|---|---|---|---|---|---|---|"]
        for r in t["recheck"]:
            out.append(f"| {r['seat']} | {r['fixed']} | {r['refuted']} | {r['better']} | {r['unchanged']} | {r['worse']} | {', '.join(r['still_open']) or 'none'} |")
        out.append("")
        for r in t["recheck"]:
            out += [f"- {r['seat']} {fid} reported {r['resolutions'][fid]}. {proof}" for fid, proof in r["proofs"].items()]
        out.append("")
    if t["positions"]:
        out += ["## Positions", ""]
        for rnd, votes in t["positions"].items():
            out.append(f"Round {rnd}:")
            for option, v in sorted(votes.items(), key=lambda kv: -len(kv[1]["seats"])):
                out.append(f"- {option}: {len(v['seats'])} seat(s), confidence sum {fmt(v['confidence'])} ({', '.join(v['seats'])})")
        for f in t["flips"]:
            out.append(f"- Changed: {f['seat']} from {f['from']} to {f['to']}. Reason given: {f['reason'] or 'none'}")
        out.append("")
    if t["counts"]:
        out += ["## Findings by severity (latest round)", "", ", ".join(f"{k}: {v}" for k, v in t["counts"].items()), ""]
    out += ["## Flags", ""]
    out += [f"- {flag}" for flag in t["flags"]] or ["- None raised by the arithmetic. This says nothing about whether the findings are true."]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Tally council seat reports (scores, re-check status, positions).")
    parser.add_argument("folder", help="Council folder with round1/ and round2/ reports, or flat reports.")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    parser.add_argument("--out", help="Also write the Markdown tally to this file.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 for an incomplete review or any unresolved finding.")
    parser.add_argument("--expect", action="append", default=[], metavar="NAME", help="Require a seat by name. Repeat for the full roster.")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8")  # Windows consoles default to cp1252 and choke on names like Tomás
    folder = pathlib.Path(args.folder)
    if not folder.is_dir():
        print(f"Not a folder: {folder}", file=sys.stderr)
        return 2
    tally = build(folder, args.expect)
    text = render(tally)
    if args.out:
        pathlib.Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(json.dumps(tally, ensure_ascii=False, indent=2) if args.json else text)
    return int(args.strict and not tally["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
