"""Load only the pinned Mem0 HTTP handlers from a verified external cache."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

import httpx

MANIFEST = json.loads(Path(__file__).with_name("mem0-upstream.json").read_text())
COMMIT = MANIFEST["commit"]
MODULES = MANIFEST["server_sha256"]


def verify(path):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(MODULES):
            raise ValueError("Unexpected Mem0 dependency contents")
        for name, digest in MODULES.items():
            if sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError(f"Mem0 checksum mismatch for {name}")


def _download(name):
    url = f"https://raw.githubusercontent.com/mem0ai/mem0/{COMMIT}/server/{name}"
    for trust_env in (True, False):
        try:
            response = httpx.get(url, timeout=15, trust_env=trust_env)
            data = response.raise_for_status().content
            if sha256(data).hexdigest() == MODULES[name]:
                return data
        except httpx.HTTPError:
            if not trust_env:
                raise
    raise ValueError(f"Unexpected upstream contents for {name}")


def server_archive(progress=None):
    base = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "mem0-demo"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = base / f"handlers-{COMMIT}.zip"
    try:
        verify(target)
        if progress:
            progress("Mem0 接口缓存校验通过")
    except (FileNotFoundError, BadZipFile, ValueError):
        if progress:
            progress(
                f"缓存缺失或无效，从 raw.githubusercontent.com 下载 {len(MODULES)} 个 Mem0 接口文件，请检查 Python 的 HTTPS_PROXY 和证书配置"
            )
        with NamedTemporaryFile(dir=base, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            with (
                ThreadPoolExecutor(max_workers=6) as pool,
                ZipFile(path, "w") as archive,
            ):
                for name, data in zip(
                    MODULES, pool.map(_download, MODULES), strict=True
                ):
                    archive.writestr(name, data)
                    if progress:
                        progress(f"Mem0 已下载并校验 {name}")
            verify(path)
            path.replace(target)
        finally:
            path.unlink(missing_ok=True)
    return target


def install_handlers(progress=None):
    """The pinned server imports db and server_state by their top-level names."""
    paths = [str(Path(__file__).with_name("adapters")), str(server_archive(progress))]
    for path in reversed(paths):
        if path not in sys.path:
            sys.path.insert(0, path)
