"""Frozen, round-specific evidence. Rechecks use a fresh pack and resumes verify stored bytes."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_BYTES = 10 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(images):
    if len(images) > 4 or sum(len(data) for _, data in images) > MAX_BYTES:
        raise ValueError("At most four screenshots, 10 MiB combined.")
    if any(mime not in MIMES or not data for mime, data in images):
        raise ValueError("Expected a nonempty PNG, JPEG, WebP or GIF.")
    return [dict(mime=mime, size=len(data), sha256=digest(data),
                 content=base64.b64encode(data).decode("ascii")) for mime, data in images]


def metadata(packed):
    return [{k: entry[k] for k in ("mime", "size", "sha256")} for entry in packed]


def unpack(packed):
    images = []
    for entry in packed:
        data = base64.b64decode(entry["content"], validate=True)
        if digest(data) != entry["sha256"] or len(data) != entry["size"]:
            raise ValueError("Queued image changed.")
        images.append((entry["mime"], data))
    return tuple(images)


def paths(folder: Path, rnd, entries):
    for i, entry in enumerate(entries, 1):
        mime = entry["mime"]
        if mime not in MIMES:
            raise ValueError("Unknown image format.")
        path = folder / "evidence" / f"round{rnd}" / f"image-{i}.{mime.split('/')[1]}"
        if path.resolve() != folder.resolve() / path.relative_to(folder):
            raise ValueError("Store images directly inside the review folder.")
        yield path


def save(folder, rnd, packed):
    for path, (_, data) in zip(paths(folder, rnd, packed), unpack(packed)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            file.write(data)


def load(folder, rnd, entries):
    if len(entries) > 4 or sum(e["size"] for e in entries) > MAX_BYTES:
        raise ValueError("Invalid image manifest.")
    images = []
    for path, entry in zip(paths(folder, rnd, entries), entries):
        if not path.is_file() or path.stat().st_size != entry["size"]:
            raise ValueError("Stored screenshot is missing or changed.")
        data = path.read_bytes()
        if digest(data) != entry["sha256"]:
            raise ValueError("Stored screenshot changed.")
        images.append((entry["mime"], data))
    return tuple(images)
