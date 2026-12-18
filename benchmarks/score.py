"""Validate and score a complete paired trial. No model calls."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

from protocol import PIN, PROJECTS, ROLES, RULES, SEEDS, parse, question, vote
from truth import evaluate

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from review import CAST, brief

ARMS = ("named", "hex")
# SHA-256 of Hex's system message, newline, and role injection before the question.
# Check every received role, including the text outside the shared question.
HEX_PREFIXES = {
    "devil": "41a821cb2a06abb2c1850c1a058bf6b0ba6b68076165220effd84223c2c7ff49",
    "maintainability": "676d2afd5801aca70d5d3ddd7125e067e4346b2ea2bb0b7de394022e44ad7f3d",
    "dx": "305c1cdcf8868bc9f54e31a4ead32551b0f10273bf1660581e4ab466d265818c",
}


def check(ok, label):
    if not ok:
        raise ValueError(f"Trial integrity check failed: {label}")


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def read_call(path, prompt, arm, base, i, model):
    record = json.loads(path.read_text(encoding="utf-8"))
    body = record["payload"]
    role = (ROLES if arm == "hex" else tuple(CAST))[i]
    check(record["seat"] == role and record["arm"] == arm, path.name)
    check(body["model"] == model and body["temperature"] == 0.7 and body["seed"] == base+i
          and body["max_tokens"] == 1024 and record["finish"] == "stop", path.name)
    messages = body["messages"]
    text = messages[-1]["content"].replace("\r\n", "\n").strip()
    check(messages[-1]["role"] == "user" and text.endswith(prompt), path.name)
    if arm == "named":
        check(len(messages) == 1 and text == brief(CAST[role], prompt), "job changed")
    else:
        check(len(messages) == 2 and messages[0]["role"] == "system" and
              text.startswith("[ROLE: ") and "[USER QUESTION]" in text, "missing Hex role")
        header = messages[0]["content"].replace("\r\n", "\n") + "\n" + text.removesuffix(prompt)
        check(digest(header) == HEX_PREFIXES[role], "different Hex system message or role")
    return record


def load(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    check(manifest["pin"] == PIN and manifest["cast"] == CAST and manifest["roles"] == list(ROLES)
          and manifest["seeds"] == list(SEEDS), "protocol changed")
    calls = {}
    for p in PROJECTS:
        prompt = question((HERE / "projects" / f"{p}.py").read_text(encoding="utf-8"))
        check(digest(prompt) == manifest["prompts"][p], f"{p} changed")
        for base in SEEDS:
            for arm in ARMS:
                calls[p, base, arm] = [
                    read_call(folder / f"{p}-{base}-{arm}-{i}.json", prompt, arm, base, i,
                              manifest["model"]) for i in range(len(ROLES))]
    check(len(list(folder.glob("*.json"))) == 1 + sum(map(len, calls.values())), "extra records")
    return calls, manifest


def panels(calls):
    truth = evaluate()
    rows = []
    for (p, seed, arm), records in calls.items():
        answers = [parse(r["answer"]) for r in records]
        for rule in RULES:
            rows.append(dict(project=p, seed=seed, arm=arm, rule=rule,
                             expected="PASS" if truth[p][rule] else "FAIL",
                             decision=vote(answers, rule) or "?",
                             votes=" ".join(a[rule] or "?" for a in answers)))
    return rows


def metrics(rows):
    correct = sum(r["expected"] == r["decision"] for r in rows)
    bugs = [r for r in rows if r["expected"] == "FAIL"]
    tp = sum(r["decision"] == "FAIL" for r in bugs)
    fp = sum(r["expected"] == "PASS" and r["decision"] == "FAIL" for r in rows)
    missed = len(bugs) - tp
    any_hits = sum("FAIL" in r["votes"].split() for r in bugs)
    any_fp = sum(r["expected"] == "PASS" and "FAIL" in r["votes"].split() for r in rows)
    return dict(correct=correct, decisions=len(rows), hits=tp, misses=missed,
                alarms=fp, abstentions=sum(r["decision"] == "?" for r in rows),
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / len(bugs) if bugs else None,
                f1=2 * tp / (2 * tp + fp + missed) if tp + fp + missed else None,
                any_hits=any_hits, any_alarms=any_fp)


def table(calls, meta, rows):
    def pct(number):
        return "n/a" if number is None else f"{100 * number:.1f}%"

    lines = ["# Paired results", "",
             f"Each panel reviewed {len(PROJECTS)*len(RULES)} requirements twice with "
             f"\x60{meta['model']}\x60 on Ollama {meta['ollama']['version']}. "
             "Each correct decision counts once. A defect means a failing requirement.", "",
             "| Panel | Correct | Detected | Missed | False alarms | No decision | Precision | Recall | F1 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in ARMS:
        m = metrics([r for r in rows if r["arm"] == arm])
        lines.append(f"| {arm} | {m['correct']}/{m['decisions']} | {m['hits']} | {m['misses']} | "
                     f"{m['alarms']} | {m['abstentions']} | {pct(m['precision'])} | "
                     f"{pct(m['recall'])} | {pct(m['f1'])} |")
    lines += ["", "## Correct decisions", "",
              "| Project | Named 173 | Hex 173 | Named 941 | Hex 941 |",
              "|---|---:|---:|---:|---:|"]
    for p in (*PROJECTS, "Total"):
        cells = [metrics([r for r in rows if r["seed"] == s and r["arm"] == a and
                          (p == "Total" or r["project"] == p)])["correct"] for s in SEEDS for a in ARMS]
        lines.append(f"| {p} | " + " | ".join(map(str, cells)) + " |")
    lines += ["", "## What one reviewer noticed", "",
              "Counting any FAIL vote surfaces minority findings. It also exposes more false alarms.", ""]
    for arm in ARMS:
        m = metrics([r for r in rows if r["arm"] == arm])
        lines.append(f"- {arm} flagged {m['any_hits']} of {m['hits']+m['misses']} defects "
                     f"and {m['any_alarms']} passing requirements.")
    lines += ["", "## Model usage and time", "",
              "| Panel | Calls | Input tokens | Output tokens | Inference seconds | Client seconds | Missing votes |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for arm in ARMS:
        records = [r for (_, _, a), group in calls.items() if a == arm for r in group]
        usage = [sum(r["usage"][key] for r in records) for key in ("prompt_tokens", "completion_tokens")]
        times = [sum(r[key] for r in records) for key in ("seconds", "wall")]
        missing = sum(r["votes"].count("?") for r in rows if r["arm"] == arm)
        lines.append(f"| {arm} | {len(records)} | {usage[0]} | {usage[1]} | "
                     f"{times[0]:.1f} | {times[1]:.1f} | {missing} |")
    lines += ["", "Times sum serial calls. Client time includes inference and, for Hex, a separate "
              "Bash startup per role. This does not measure parallel end-to-end latency.", "",
              f"Model digest \x60{meta['digest']}\x60. Upstream \x60{PIN}\x60.", "",
              "See the [individual votes](votes.csv). "
              "These are classification scores. A correct label can still have a bad explanation.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, help="directory for RESULTS.md and votes.csv")
    args = parser.parse_args()
    calls, meta = load(args.folder)
    rows = panels(calls)
    report = table(calls, meta, rows)
    print(report)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        (args.out / "votes.csv").write_bytes(buf.getvalue().encode())
        (args.out / "RESULTS.md").write_bytes(report.encode())


if __name__ == "__main__":
    main()
