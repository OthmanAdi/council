"""Recompute panel recall from the released adjudications. No inference or network."""
import argparse
import itertools
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PROJECTS = ("app", "cli", "pwf", "web")
HOSTS = ("claude", "codex")
CONDITIONS = ("source", "tools")
METHODS = ("council", "hex")
LABELS = {"council": "Council", "hex": "Hex", "claude": "Claude Code", "codex": "Codex",
          "source": "Source only", "tools": "Tools available"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tally(rows):
    bugs = {key: {b["id"] for b in read(HERE / "oracle" / key / "meta.json")["bugs"]} for key in PROJECTS}
    expected = set(itertools.product(CONDITIONS, HOSTS, METHODS, PROJECTS, range(3)))
    hits, reports = {}, {}
    for r in rows:
        key = (r["mode"], r["host"], r["method"], r["project"], r["seat"])
        if key not in expected:
            raise ValueError(f"Unknown or duplicate assessment: {key}")
        expected.remove(key)
        digest = r["answer_sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Missing answer fingerprint: {key}")
        group = (key[0], key[1], key[2], key[-1], key[3] if key[0] == "source" else PROJECTS.index(key[3]) // 2)
        if reports.setdefault(group, digest) != digest:
            raise ValueError(f"Two assessments do not reference the same paired report: {key}")
        if (not set(r["matched"]).issubset(bugs[key[3]]) or
                not all(isinstance(s, str) and s.strip() for s in r["matched"].values())):
            raise ValueError(f"Incorrect or missing match description: {key}")
        hits.setdefault(key[:3], set()).update(r["matched"])
    if expected:
        raise ValueError(f"Missing {len(expected)} assessments")
    return hits, bugs


def report(rows):
    hits, bugs = tally(rows)
    lines = ["# Historical bugs found", "",
             "One point per historical defect identified by at least one reviewer. "
             "Repeated findings count once per panel. Three defects per project.", "",
             "| Access | Host | Method | Django | pflag | Planning with Files | Marked | Total |",
             "|---|---|---|---:|---:|---:|---:|---:|"]
    for key in itertools.product(CONDITIONS, HOSTS, METHODS):
        scores = [len(hits[key] & group) for group in bugs.values()]
        lines.append("| " + " | ".join([LABELS[k] for k in key] + list(map(str, scores))
                                       + [f"**{sum(scores)}/12**"]) + " |")
    for mode in CONDITIONS:
        lines.extend(["", "## " + LABELS[mode], "",
                      "The links show the upstream fixes. A dash means no matching report.", "",
                      "| Fix | Historical defect | Claude Code · Council | Claude Code · Hex | Codex · Council | Codex · Hex |",
                      "|---|---|---|---|---|---|"])
        for project in PROJECTS:
            meta = read(HERE / "oracle" / project / "meta.json")
            for b in meta["bugs"]:
                url = f"https://github.com/{meta['repo']}/commit/{b['fix']}"
                values = ["hit" if b["id"] in hits[mode, host, arm] else "–"
                          for host, arm in itertools.product(HOSTS, METHODS)]
                lines.append(f"| [{b['id']}]({url}) | {b['title']} | " + " | ".join(values) + " |")
    lines += ["", "See the [protocol](PROTOCOL.md), [adjudications](evidence.json) and "
              "[executable regression checks](oracle/README.md).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    output = report(read(HERE / "evidence.json"))
    if args.out:
        args.out.write_bytes(output.encode())
    print(output)
