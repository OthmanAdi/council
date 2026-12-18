"""Real detached processes with a local fake reviewer. No model or API access."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "background.py"
FAKE = """
import os, sys, time
from pathlib import Path
import background

def run_background(payload, job_id):
    secret = payload["plan"]["question"]
    assert secret.startswith("not-for-logs") and secret not in repr(sys.argv)
    assert os.environ["COUNCIL_TEST_VALUE"] == "private-token"
    print("private-token", secret)
    action = payload["action"]
    folder = Path(payload["folder"])
    if action == "raise":
        raise RuntimeError(secret)
    if action == "crash":
        os._exit(5)
    if action == "wait":
        (folder / job_id).touch()
        deadline = time.monotonic() + 10
        while not background.cancelled(job_id) and not (folder / "release").exists():
            if time.monotonic() > deadline:
                return 2
            time.sleep(.025)
    return payload["rc"]
"""


class BackgroundTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.review = self.root / "review folder"
        self.review.mkdir()
        self.jobs = self.root / "jobs"
        self.env = patch.dict(os.environ, {"COUNCIL_JOB_DIR": str(self.jobs),
                                            "COUNCIL_TEST_VALUE": "private-token"})
        self.env.start()
        self.addCleanup(self.env.stop)
        dest = self.root / "background.py"
        shutil.copyfile(SCRIPT, dest)
        (self.root / "council.py").write_text(FAKE, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("job_test", dest)
        self.bg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.bg)
        self.cli = argparse.ArgumentParser()
        self.bg.add_commands(self.cli.add_subparsers(dest="command", required=True))

    def payload(self, action="ok", rc=0):
        return dict(folder=str(self.review), command="run", action=action, rc=rc,
                    plan={"question": "not-for-logs ★" + "x" * 100_000})

    def launch(self, *args):
        return self.bg.launch(self.review, self.payload(*args))

    def handle(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = self.bg.handle(self.cli.parse_args([*args, "--json"]))
        return code, json.loads(out.getvalue())

    def result(self, job):
        return self.handle("result", job, "--wait", "12")

    def test_detached_cli_with_fake_provider(self):
        # A separate process cannot inherit a mock in this interpreter.
        package = self.root / "scripts"
        package.mkdir()
        for path in SCRIPT.parent.glob("*.py"):
            shutil.copyfile(path, package / path.name)
        with (package / "providers.py").open("a", encoding="utf-8") as f:
            f.write("""
def ask(*args, **kwargs):
    return '{"observed":"Synthetic check passed.","assumption":"Single input only.","findings":[]}'
""")

        def invoke(*args):
            return subprocess.check_output(
                [sys.executable, "-B", str(package / "council.py"), *args],
                cwd=self.root, encoding="utf-8", timeout=15)

        folder = self.review / "offline"
        args = ["run", str(folder), "--model", "ollama:fake", "--question", "Local example", "--async"]
        invoke(*args)
        self.assertFalse(folder.exists())
        self.assertFalse(self.jobs.exists())
        started = invoke(*args, "--execute")
        job = re.search(r"Queued ([0-9a-f]{16})", started).group(1)
        row = json.loads(invoke("result", job, "--wait", "10", "--json"))
        self.assertEqual(row["status"], "complete")
        self.assertNotIn("result", row)
        detail = json.loads(invoke("result", job, "--show", "--json"))
        self.assertIn("Synthetic check passed.", detail["result"])
        self.assertTrue((folder / "index.html").is_file())
        state = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(state["job_id"], job)
        self.assertFalse(state["active"])
        self.assertTrue(all(s["status"] == "complete" for s in state["seats"]))

    def test_worker_outlives_launcher_and_never_logs_payload(self):
        # The child must be free of its launcher's inherited console and streams.
        args = [sys.executable, "-B", "-c",
                "import json,sys,background; from pathlib import Path; "
                "p=json.load(sys.stdin); print(background.launch(Path(p['folder']),p))"]
        proc = subprocess.run(args, cwd=self.root, timeout=8, input=json.dumps(self.payload("wait")),
                              text=True, capture_output=True, check=True)
        job = proc.stdout.strip()
        self.assertRegex(job, r"^[a-f0-9]{16}$")
        self.assertEqual(self.handle("result", job)[0], 3)
        (self.review / "release").touch()
        code, result = self.result(job)
        self.assertEqual((code, result["status"]), (0, "complete"))
        self.assertTrue((self.review / job).is_file())
        for path in (self.jobs / job).iterdir():
            data = path.read_bytes()
            self.assertNotIn(b"private-token", data)
            self.assertNotIn(b"not-for-logs", data)
        self.assertEqual(self.handle("cancel", job)[1]["status"], "complete")
        self.assertFalse(self.bg.cancelled(job))

    def test_concurrent_jobs_do_not_share_cancellation(self):
        with ThreadPoolExecutor(2) as pool:
            one, two = list(pool.map(self.launch, ["wait", "wait"]))
        self.assertNotEqual(one, two)
        deadline = time.monotonic() + 6
        while not (self.review / one).exists() and time.monotonic() < deadline:
            time.sleep(.025)
        self.assertTrue((self.review / one).exists())
        self.assertEqual(self.handle("cancel", one)[0], 0)
        code, result = self.result(one)
        self.assertEqual((code, result["status"]), (2, "cancelled"))
        self.assertFalse(self.bg.cancelled(two))
        (self.review / "release").touch()
        self.assertEqual(self.result(two)[0], 0)
        self.assertFalse(self.bg.cancelled(None))
        self.assertEqual({j["id"] for j in self.handle("jobs")[1]}, {one, two})

    def test_open_failed_and_interrupted_states(self):
        for action, rc, status in (("ok", 1, "open"), ("ok", 2, "failed"),
                                   ("raise", 0, "failed"), ("crash", 0, "interrupted")):
            with self.subTest(status=status):
                code, result = self.result(self.launch(action, rc))
                self.assertEqual(result["status"], status)
                self.assertEqual(code, 1 if status == "open" else 2)
                self.assertNotIn("not-for-logs", str(result))

    def test_launch_failure_and_bad_ids(self):
        with patch.object(self.bg.subprocess, "Popen", side_effect=OSError("private-token")):
            with self.assertRaisesRegex(ValueError, "Could not launch"):
                self.launch()
        row = self.handle("jobs")[1][0]
        self.assertEqual(row["status"], "failed")
        for value in ("../job", "0" * 16 + "/../escape", "A"*16, "a"*16):
            with self.assertRaises(ValueError):
                self.handle("cancel", value)
        with self.assertRaises(ValueError):
            self.bg.launch(self.review, {"command": "private-token"})
        with patch.dict(os.environ, {"COUNCIL_JOB_DIR": "./unsafe"}):
            with self.assertRaises(ValueError):
                self.handle("jobs")

    def test_no_follow_through_linked_job_directories(self):
        self.assertEqual(self.handle("jobs"), (0, []))
        self.assertFalse(self.jobs.exists())
        self.jobs.mkdir(mode=0o700)
        link_id = "f"*16
        try:
            (self.jobs / link_id).symlink_to(self.review, target_is_directory=True)
        except (OSError, NotImplementedError):
            # Windows may disallow symlink creation without developer mode.
            info = Mock(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            path = Mock()
            path.lstat.return_value = info
            with self.assertRaises(ValueError):
                self.bg._check(path, directory=True)
            return
        with self.assertRaises(ValueError):
            self.handle("cancel", link_id)
        self.assertFalse((self.review / "cancel").exists())

    def test_metadata_hard_link_rejected(self):
        job = self.launch()
        self.assertEqual(self.result(job)[0], 0)
        os.link(self.jobs / job / "job.json", self.root / "other.json")
        with self.assertRaises(ValueError):
            self.handle("cancel", job)

    def test_bad_record_cannot_break_queue_and_stale_launch_expires(self):
        broken, stale = "e"*16, "c"*16
        self.jobs.mkdir(mode=0o700)
        for jid in (broken, stale):
            path = self.jobs / jid
            path.mkdir(mode=0o700)
            (path / "lease").touch(mode=0o600)
            data = dict(id=jid, folder=str(self.review), created=time.time()-120,
                        digest="0"*64, command="run" if jid == stale else [])
            self.bg._write(path, data, "queued")
        code, records = self.handle("jobs")
        self.assertEqual(code, 0)
        self.assertEqual([(r["id"], r["status"]) for r in records], [(stale, "interrupted")])
        self.assertEqual(self.result(stale)[0], 2)
