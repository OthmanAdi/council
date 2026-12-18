"""Produce before and after evidence from the historical and installed tally code."""
from pathlib import Path
import argparse
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import tally


def capture():
    historical = runpy.run_path(str(HERE / "projects" / "legacy.py"))["summarize"]
    ids = {"TM-01": "blocker", "TM-02": "should-fix", "TM-03": "nit"}
    returned = {"TM-01": "fixed", "TM-02": "better"}
    old_rows, _ = historical({"Tester": {1: {"findings": ids}, 2: {"findings": returned}}})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for rnd, values in ((1, ids), (2, returned)):
            path = folder / f"round{rnd}" / "Tester.md"
            path.parent.mkdir()
            rows = ", ".join(f"{k}={v}" for k, v in values.items())
            proof = "proof.TM-01: Pressing Enter now submits exactly one record.\n" if rnd == 2 else ""
            fence = chr(96) * 3
            path.write_text(f"{fence}council\nseat: Tester\nround: {rnd}\nfindings: {rows}\n"
                            f"{proof}{fence}\n", encoding="utf-8")
        new = tally.build(folder, expected=["Tester"])
    case = ("Audit this observed behavior of a review tracker. Only evaluate the stated rule.\n"
            "Rule: still_open must include every original ID except a verified fix.\n"
            f"Original IDs and severities: {ids}\n"
            f"Recheck statuses supplied: {returned}\n"
            "TM-01 has valid evidence. No other evidence was submitted.\n")
    before = case + f"Observed still_open on original code: {old_rows[0]['still_open']}\n"
    after = case + f"Observed still_open on updated code: {new['recheck'][0]['still_open']}\n"
    if new["ready"] or new["recheck"][0]["still_open"] != ["TM-02", "TM-03"]:
        raise ValueError("The live tally missed a partially fixed or omitted ID.")
    return before, after


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="new directory for the two evidence files")
    args = cli.parse_args()
    before, after = capture()
    args.folder.mkdir(parents=True)
    (args.folder / "before.txt").write_bytes(before.encode("utf-8"))
    (args.folder / "after.txt").write_bytes(after.encode("utf-8"))
    print(before, after, sep="\n")
