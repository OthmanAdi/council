"""Run actual seat calls against the same local Ollama server. Never loads truth.py."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.request import build_opener, ProxyHandler

from meter import meter
from protocol import PIN, PROJECTS, ROLES, SEEDS, question

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from review import CAST, brief
from providers import ask


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def upstream(args, role, prompt, host, work):
    # Keep upstream discovery, cache and context out of the results.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("COUNCIL_", "OLLAMA_")) and k not in ("BASH_ENV", "ENV")}
    env.update(OLLAMA_HOST=host, OLLAMA_MODEL=args.model, COUNCIL_TIMEOUT="240",
               NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
    proc = subprocess.run([args.bash, "--noprofile", "--norc",
                           (args.hex / "scripts/query-council.sh").as_posix(),
                           "--providers=ollama", "--roles=" + role, "--no-auto-context",
                           "--no-cache", "--no-pane", "--", prompt],
                          cwd=work, env=env, encoding="utf-8", capture_output=True, timeout=300)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1200:])
    result = json.loads(proc.stdout)["round1"]["ollama"]
    if (result["status"] != "success" or result["cached"] or result["role"] != role
            or result["model"] != args.model or result.get("model_fallback")):
        raise RuntimeError(str(result)[:500])
    return result["response"].strip()


def collect(args, arm, i, prompt, seed):
    seat = ROLES[i] if arm == "hex" else list(CAST)[i]
    with tempfile.TemporaryDirectory() as work, meter(args.port, args.model, seed) as (host, calls):
        start = time.monotonic()
        if arm == "hex":
            answer = upstream(args, seat, prompt, host, work)
        else:
            with patch.dict(os.environ, {"OLLAMA_HOST": host}):
                answer = ask("ollama", args.model, brief(CAST[seat], prompt), 240)
        elapsed = time.monotonic() - start
    if len(calls) != 1 or calls[0]["finish"] != "stop":
        raise RuntimeError("Require one complete inference per seat.")
    call = calls[0]
    delivered = call["payload"]["messages"][-1]["content"].replace("\r\n", "\n").strip()
    if not delivered.endswith(prompt):
        raise RuntimeError(f"Question altered in transit for {seat}, sha256={digest(delivered)}")
    return dict(call, wall=round(elapsed, 3), arm=arm, seat=seat, answer=answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hex", type=Path, required=True, help="Trusted, clean, pinned upstream checkout")
    parser.add_argument("--bash", default="bash")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default="qwen2.5:14b")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.hex = args.hex.resolve()
    git = ["git", "-C", str(args.hex)]
    if (subprocess.check_output(git + ["rev-parse", "HEAD"]).decode().strip() != PIN
            or subprocess.check_output(git + ["status", "--porcelain"])):
        raise SystemExit("Require a clean checkout at " + PIN)
    opener = build_opener(ProxyHandler({}))
    def api(name):
        with opener.open(f"http://127.0.0.1:{args.port}/api/{name}", timeout=10) as f:
            return json.load(f)
    model = next(m for m in api("tags")["models"] if m["name"] == args.model)
    questions = {p: question((HERE / "projects" / (p + ".py")).read_text(encoding="utf-8"))
                 for p in PROJECTS}
    manifest = dict(pin=PIN, model=model["name"], digest=model["digest"], ollama=api("version"),
                    prompts={p: digest(q) for p, q in questions.items()}, roles=ROLES,
                    cast=CAST, seeds=SEEDS, template=digest(brief("", "")), temperature=0.7,
                    max_tokens=1024, repetitions="one per seed", order="alternate arm first by pair")
    args.out.mkdir(parents=True, exist_ok=True)
    pin = args.out / "manifest.json"
    frozen = json.dumps(manifest, indent=2, sort_keys=True)
    if pin.exists() and pin.read_text(encoding="utf-8") != frozen:
        raise SystemExit("Run changed. Preserve these receipts and use a new --out.")
    pin.write_text(frozen, encoding="utf-8")
    n = 0
    for s, base in enumerate(SEEDS):
        for j, (name, prompt) in enumerate(questions.items()):
            for i in range(len(ROLES)):
                arms = ["hex", "named"]
                if (s + i + j) % 2:
                    arms.reverse()
                for arm in arms:
                    n += 1
                    target = args.out / f"{name}-{base}-{arm}-{i}.json"
                    if target.exists():
                        continue
                    print(f"{n}/{len(PROJECTS)*len(SEEDS)*len(ROLES)*2} {target.stem}", flush=True)
                    data = collect(args, arm, i, prompt, base + i)
                    tmp = target.with_suffix(".tmp")
                    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp.replace(target)


if __name__ == "__main__":
    main()
