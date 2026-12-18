"""Download pinned public GitHub snapshots into a new, private scratch tree."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen
import zipfile

HERE = Path(__file__).resolve().parent


def unpack(archive, dest, revision):
    """Keep regular files only. Strip the codeload archive's top-level folder."""
    dest.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            head, _, name = entry.filename.partition("/")
            target = (dest / name).resolve()
            if not head.endswith("-" + revision) or not name or dest not in target.parents:
                raise ValueError(f"Unexpected archive path: {entry.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)


def prepare(root, cache):
    root.mkdir(parents=True, exist_ok=False)
    for project in ("app", "cli", "pwf", "web"):
        meta = json.loads((HERE / project / "meta.json").read_text(encoding="utf-8"))
        revisions = {"source": meta["base"], **{b["id"]: b["fix"] for b in meta["bugs"]}}
        for name, revision in revisions.items():
            dest = root / project / name
            print(f"{project}/{name}  {meta['repo']}  {revision}", flush=True)
            if cache:
                unpack(cache / f"{revision}.zip", dest, revision)
                continue
            url = f"https://codeload.github.com/{meta['repo']}/zip/{revision}"
            with tempfile.TemporaryFile() as archive:
                with urlopen(url, timeout=120) as response:
                    shutil.copyfileobj(response, archive)
                unpack(archive, dest, revision)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, help="new scratch directory")
    cli.add_argument("--archives", type=Path, help="use local <sha>.zip codeload archives offline")
    args = cli.parse_args()
    prepare(args.root.resolve(), args.archives)
