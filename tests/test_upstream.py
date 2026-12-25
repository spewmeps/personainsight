"""Verify the pinned server and require a complete, editable Dashboard checkout."""

import hashlib
import json
import os
from pathlib import Path

from backend.server.upstream import MODULES, server_archive

ROOT = Path(__file__).resolve().parents[1]


def test_upstream():
    manifest = json.loads((ROOT / "backend/server/mem0-upstream.json").read_text())
    server_archive()
    files = manifest["dashboard"]
    modified = []
    for name, expected in files.items():
        path = ROOT / name
        assert path.is_file(), f"Missing upstream file: {name}"
        data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
        oid = hashlib.sha1(
            b"blob %d\0" % len(data) + data, usedforsecurity=False
        ).hexdigest()
        if oid != expected:
            modified.append(name)
    print(
        manifest["commit"],
        len(MODULES),
        "upstream modules verified;",
        len(files),
        "Dashboard files present,",
        len(modified),
        "customized",
    )


if __name__ == "__main__":
    test_upstream()
