"""Prepare isolated inputs and score blind, tool-enabled host reviewers.

The host launches the reviewers. This never calls an agent or runs their code.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from protocol import PIN, PROJECTS, ROLES, RULES, vote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from review import CAST

ORDER = ["a", "b", "c", "d", "e", "f"]
ASSIGN = dict(zip(ORDER, ["named", "hex", "hex", "named", "named", "hex"]))
JOBS = (
    "Run small boundary cases against the real code. Vary one condition at a time.",
    "Run multi-step, reordered or repeated inputs against the real code. Trace what persists.",
    "Run adversarial examples against a simple independent calculation. Try to refute your own finding.",
)


def verify_inputs(folder):
    """Detect drift from the recorded host prompts, source files and test oracle."""
    meta = json.loads((HERE / "host-manifest.json").read_text(encoding="utf-8"))
    def check(path, expected):
        digest = hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        if digest != expected:
            raise ValueError(f"{path} differs from the recorded host trial")
    check(HERE / "truth.py", meta["truth_sha256"])
    for name in ORDER:
        check(folder / name / "prompt.md", meta["prompt_sha256"][name])
        for p in PROJECTS:
            check(folder / name / f"{p}.py", meta["source_sha256"][p])


COMMON = """Review all five Python files in your assigned folder against their numbered requirements.
Judge each requirement in isolation, using the implementation's intermediate values when checking later steps.
Do not invent requirements. Use up to 12 tool calls. You may run Python with -B for checks.
Work only within this folder. No network, other folders, hidden tests, other reviewers or edits to inputs.
Write votes.tsv here as your sole required artifact, UTF-8, no header or fences, exactly 30 lines.
Each line has FOUR tab-separated fields: filename stem, requirement ID (R1 to R6), PASS or FAIL,
then the concrete evidence. A failure needs an example, expected and actual. A pass needs supporting
code or a result. Judge all 30 separately. You may also save your own probe.py and outputs here.
Return a concise Markdown assessment including what you actually ran.
"""


def prepare(folder, upstream, bash):
    if (subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"]).decode().strip() != PIN
            or subprocess.check_output(["git", "-C", str(upstream), "status", "--porcelain"])):
        raise ValueError("Check upstream revision and status.")
    template = (upstream / "skills/local-council-execution/agent-prompt-template.md").read_text(
        encoding="utf-8").split("\x60\x60\x60\n{ROLE_INJECTED_QUESTION}", 1)[1].split("\n\x60\x60\x60")[0]
    folder.mkdir(parents=True, exist_ok=True)
    for n, label in enumerate(ORDER):
        dest = folder / label
        dest.mkdir()
        for p in PROJECTS:
            (dest / f"{p}.py").write_bytes((HERE / "projects" / f"{p}.py").read_bytes())
        i = n // 2
        if ASSIGN[label] == "hex":
            result = subprocess.check_output(
                [bash, "--noprofile", "--norc", "-c",
                 'source scripts/lib/roles.sh && build_prompt_with_role "$1" "$2"',
                 "_", COMMON, ROLES[i]], cwd=upstream, encoding="utf-8")
            prompt = result.strip() + template
        else:
            prompt = (list(CAST.values())[i] + "\n" + JOBS[i] +
                      "\nReview independently. Separate observed facts from assumptions. "
                      "Do not accept a restatement of the requirement as evidence. Retain the probe "
                      "and its output. Identify what would disprove your diagnosis.\n\n" + COMMON)
        (dest / "prompt.md").write_bytes(prompt.encode("utf-8"))
    verify_inputs(folder)


def score(folder, out):
    verify_inputs(folder)
    from score import metrics
    from truth import evaluate
    truth = evaluate()
    known = {(project, rule) for project in PROJECTS for rule in RULES}
    votes = {}
    for name in ORDER:
        for p in PROJECTS:
            if (folder / name / f"{p}.py").read_bytes() != (HERE / "projects" / f"{p}.py").read_bytes():
                raise ValueError(f"{name} source changed")
        rows = {}
        for line in (folder / name / "votes.tsv").read_text(encoding="utf-8-sig").splitlines():
            p, r, value, why = line.split("\t", 3)
            if (p, r) in rows or value not in ("PASS", "FAIL") or not why.strip():
                raise ValueError(f"{name} invalid or duplicate vote for {p} {r}")
            rows[p, r] = value
        if set(rows) != known:
            raise ValueError(f"{name} wrong scope {set(rows) ^ known}")
        votes[name] = rows
    records = []
    for arm in ("named", "hex"):
        panel = [votes[name] for name in ORDER if ASSIGN[name] == arm]
        rows = [dict(project=p, arm=arm, rule=r, expected="PASS" if truth[p][r] else "FAIL",
                     decision=vote(panel, (p, r)), votes=" ".join(v[p, r] for v in panel))
                for p, r in sorted(known)]
        print(arm, json.dumps(metrics(rows)))
        records.extend(rows)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, help="trusted upstream checkout")
    action.add_argument("--score", type=Path, help="CSV to write")
    cli.add_argument("--bash", default="bash")
    args = cli.parse_args()
    if args.prepare:
        prepare(args.folder, args.prepare, args.bash)
    else:
        score(args.folder, args.score)
