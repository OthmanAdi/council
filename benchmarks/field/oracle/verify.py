"""Replay each historical defect on the base snapshot and on its own upstream fix."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def probe(project, checkout, bug):
    if project == "pwf":
        command, plan = bug["witness"].split("\n\ntask_plan.md\n")
        validate = command.endswith(" -Validate")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PWF_")
               and k not in ("PLANNING_DISABLED", "PLAN_ID")}
        with tempfile.TemporaryDirectory() as work:
            plan_path = Path(work) / "task_plan.md"
            plan_path.write_bytes(plan.encode())
            cmd = ["pwsh", "-NoProfile", "-NonInteractive", "-File",
                   str(checkout / "scripts/check-complete.ps1"), "-PlanFile", str(plan_path)]
            if validate:
                cmd.append("-Validate")
            run = subprocess.run(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                 capture_output=True, encoding="utf-8", timeout=30)
        if run.stderr.strip():
            raise RuntimeError(run.stderr)
        return [run.returncode, run.stdout.strip().splitlines()[0]]

    env = os.environ.copy()
    if project == "app":
        cmd = [sys.executable, "-I", "-B", str(HERE / "app/probe.py"), bug["function"], bug["argument"]]
    elif project == "cli":
        env.update(GOWORK="off", GOFLAGS="-mod=readonly", GOENV="off",
                   GOTOOLCHAIN="local", GOPROXY="off", GOSUMDB="off", CGO_ENABLED="0")
        cmd = ["go", "run", str(HERE / "cli/probe.go")]
    elif project == "web":
        cmd = ["node", "--experimental-transform-types", "--disable-warning=ExperimentalWarning",
               str(HERE / "web/probe.mjs"), bug["witness"]]
    else:
        raise ValueError(project)
    result = json.loads(subprocess.check_output(cmd, cwd=checkout, env=env, timeout=90))
    return result[bug["id"]] if project == "cli" else result


def verify(root):
    recorded = read_json(HERE / "results.json")
    for project in ("app", "cli", "pwf", "web"):
        meta = read_json(HERE / project / "meta.json")
        for bug in meta["bugs"]:
            key = bug["id"]
            for folder, side in (("source", "before"), (key, "after")):
                tree = root / project / folder
                code = (tree / meta["focus"][0]).read_bytes().replace(b"\r\n", b"\n")
                if hashlib.sha256(code).hexdigest() != recorded["sha256"][folder if side == "after" else project]:
                    raise ValueError(f"{key} {side}: unexpected source hash")
                observed = probe(project, tree, bug)
                if observed != recorded[key][side]:
                    raise ValueError(f"{key} {side}: unexpected output {observed!r}")
            if recorded[key]["before"] == recorded[key]["after"]:
                raise ValueError(f"{key}: no change")
            print(f"{key}  reproduced on {meta['base'][:8]}  corrected at {bug['fix'][:8]}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, help="scratch tree from prepare.py")
    verify(cli.parse_args().root.resolve())
