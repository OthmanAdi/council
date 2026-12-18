#!/usr/bin/env python3
"""Compare independent checks against a frozen list of requirements, without voting."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


def entries(path: Path, scope=None):
    rows = {}
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        parts = [v.strip() for v in line.split("\t")]
        key = tuple(parts[:2])
        if len(parts) != (2 if scope is None else 4) or not all(parts) or key in rows:
            raise ValueError(f"{path.name} line {n} has missing, extra or duplicate fields.")
        if scope is not None and (key not in scope or parts[2] not in ("PASS", "FAIL", "UNKNOWN")):
            raise ValueError(f"{path.name} line {n} has an unexpected requirement or result.")
        rows[key] = parts[2:]
    if scope is None and not rows:
        raise ValueError("List the requirements first.")
    return rows


def compare(scope_file: Path, assigned: dict[str, Path]):
    """Surface lone counterexamples, disagreements and unexamined requirements."""
    if not assigned:
        raise ValueError("Name every expected reviewer.")
    scope = entries(scope_file)
    seats = {name: entries(path, scope) if path.exists() else {} for name, path in assigned.items()}
    checks = []
    for project, rule in scope:
        evidence = {seat: rows.get((project, rule), ["MISSING", "No response."])
                    for seat, rows in seats.items()}
        labels = {row[0] for row in evidence.values()}
        if "FAIL" in labels:
            status = "DISPUTED" if "PASS" in labels else "FAIL"
        elif labels == {"PASS"}:
            status = "SUPPORTED"
        else:
            status = "GAP"
        checks.append(dict(project=project, rule=rule, status=status, evidence=evidence))
    return {"covered": all(r["status"] == "SUPPORTED" for r in checks), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=Path, help="TSV with project and requirement ID")
    parser.add_argument("--seat", action="append", required=True, help="NAME=checks.tsv, repeat for each reviewer")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    assigned = {}
    try:
        for pair in args.seat:
            name, _, file = pair.partition("=")
            if not name.strip() or not file or name.casefold() in {s.casefold() for s in assigned}:
                raise ValueError("Give each seat a distinct name and a path.")
            assigned[name] = Path(file)
        if len(set(p.resolve() for p in assigned.values())) != len(assigned):
            raise ValueError("Use a separate file for each seat.")
        result = compare(args.requirements, assigned)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for row in result["checks"]:
            print(row["project"], row["rule"], row["status"])
            if row["status"] != "SUPPORTED":
                for seat, (label, observation) in row["evidence"].items():
                    print(f"  {seat} {label}  {observation}")
        print("Reproduce disputed findings. Check the evidence behind supported claims.")
    return int(not result["covered"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
