"""Offline setup for the original GaussDB 8.x x86_64 client bundles."""

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path

from dotenv import dotenv_values, set_key

WHEEL = "gaussdb-1.0.4-py3-none-any.whl"
# SHA256SUMS from the project's 505.2.1.SPC1000 offline kit.
HASHES = {
    "Centralized.tar.gz": "ee12eafb8be197b544251248bf0c597985da8b2f9e4fb2afd6a399a02b132526",
    "Distributed.tar.gz": "0ab12571c6950b564e6a0af4d2f9d64176940a4266efc433e9c83fad52f3cc9e",
    WHEEL: "a7c9270a94ec0cf7d63336bbb301e7322d87773c00342c7444c627d7d6afcae4",
}
KEY = "MEM0_GAUSSDB_LIB_DIR"
NEEDS_ADAPTER = 42


def verified(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != HASHES[path.name]:
        sys.exit(f"[失败] {path.name} 与项目离线包 SHA256 不符，请核对版本和来源。")
    return data


def ensure_package(source):
    if find_spec("gaussdb") is not None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        wheel = Path(tmp) / WHEEL
        wheel.write_bytes(verified(source / WHEEL))
        if find_spec("pip"):
            cmd = [sys.executable, "-m", "pip", "install"]
        elif shutil.which("uv"):
            cmd = ["uv", "pip", "install", "--python", sys.executable]
        else:
            sys.exit("[失败] 当前环境缺少 pip 和 uv。")
        subprocess.run(
            [*cmd, "--no-index", "--find-links", str(source), str(wheel)], check=True
        )


def check_client():
    from ctypes.util import find_library

    from personainsight.repositories.db_driver import driver, gaussdb_lib_dir

    lib = gaussdb_lib_dir()
    if not (lib / "adapter").is_dir() and not find_library("pq"):
        sys.exit(NEEDS_ADAPTER)
    driver()
    expected = (lib / "libpq.so.5").resolve()
    maps = Path("/proc/self/maps").read_text().splitlines()
    if not any(line.endswith(" " + str(expected)) for line in maps):
        sys.exit("未加载指定的 libpq.so.5")
    from gaussdb.conninfo import conninfo_to_dict

    conninfo_to_dict("host=127.0.0.1 port=5432 dbname=diag user=diag")
    print("[通过] 客户端加载与参数解析", expected)


def probe(lib):
    # A bad ABI can segfault during parameter parsing. Keep it out of this process.
    return subprocess.run(
        [
            "bash",
            "-ec",
            'source scripts/database/gaussdb/env.sh "$1"; exec "$1" "$2" --probe',
            "probe",
            sys.executable,
            __file__,
        ],
        env=dict(os.environ, MEM0_GAUSSDB_LIB_DIR=str(lib)),
        check=False,
    ).returncode


def bind_private_adapter(source, lib):
    # On minimal hosts ctypes.find_library needs ld/objdump even with LD_LIBRARY_PATH.
    # Bind only a private copy of the known wheel, never edit site-packages.
    print("系统无法定位 libpq，使用离线 wheel 的专用副本。")
    adapter = lib / "adapter"
    with zipfile.ZipFile(BytesIO(verified(source / WHEEL))) as wheel:
        wheel.extractall(adapter)
    wrapper = adapter / "gaussdb/pq/_pq_ctypes.py"
    code = wrapper.read_text()
    marker = "libname = find_libpq_full_path()"
    if code.count(marker) != 1:
        sys.exit("[失败] 无法定位离线驱动的 libpq 加载入口。")
    wrapper.write_text(code.replace(marker, f"libname = {str(lib / 'libpq.so.5')!r}"))


def save_config(path, original, value):
    # Keep secrets in private files and preserve the original owner's access.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / ".env"
        staged.write_bytes(original)
        set_key(str(staged), KEY, value)
        if dotenv_values(staged).get(KEY) != value:
            sys.exit("[失败] 无法校验新配置。")
        if path.read_bytes() != original:
            sys.exit("[失败] 检查期间 .env 已变化，请重试。")
        info = path.stat()
        if os.geteuid() == 0:
            os.chown(staged, info.st_uid, info.st_gid)
        shutil.copymode(path, staged)
        backup_dir = path.parent / ".runtime"
        backup_dir.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=backup_dir, prefix="gaussdb.env.", delete=False
        ) as backup:
            backup.write(original)
        print("原配置备份:", backup.name)
        os.replace(staged, path)


def main():
    root = Path(os.getenv("PERSONA_ROOT") or Path.cwd()).resolve()
    path = root / ".env"
    if path.is_symlink() or not path.is_file():
        sys.exit("[失败] 自动修复需要常规文件 .env。")
    original = path.read_bytes()
    config = {**dotenv_values(path), **os.environ}
    if (config.get("MEM0_DB_DRIVER") or "").strip().lower() != "gaussdb":
        sys.exit("[失败] 请先在 .env 中选择 MEM0_DB_DRIVER=gaussdb。")
    if not config.get("MEM0_DB_DSN"):
        sys.exit("[失败] 请先配置 MEM0_DB_DSN。")
    if KEY in os.environ:
        sys.exit(f"[失败] 进程环境会覆盖 .env，请先 unset {KEY} 后重试。")
    source = root / (config.get("MEM0_GAUSSDB_DRIVER_DIR") or ".runtime/gaussdb-check")
    mode = config.get("MEM0_GAUSSDB_MODE")
    current = config.get(KEY)
    if current and (root / current / "libpq.so.5").is_file():
        marker = root / current / ".persona-gaussdb-kit"
        same_mode = not mode or not marker.is_file() or marker.read_text() == mode
        ensure_package(source)
        if same_mode and probe(root / current) == 0:
            print("现有客户端可用，保留 .env。")
            return

    if mode not in ("Centralized", "Distributed"):
        sys.exit("[失败] 请指定 MEM0_GAUSSDB_MODE=Centralized 或 Distributed。")
    if sys.platform != "linux" or platform.machine() != "x86_64":
        sys.exit("[失败] 此离线包仅适用于 Linux x86_64。")
    archive = source / f"{mode}.tar.gz"
    print("校验离线包:", archive)
    data = verified(archive)
    ensure_package(source)
    runtime = root / ".runtime"
    runtime.mkdir(exist_ok=True)
    client = Path(tempfile.mkdtemp(dir=runtime, prefix=f"gaussdb-{mode}-"))
    try:
        with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as tar:
            tar.extractall(client, filter="data")
        lib = client / "lib"
        if not (lib / "libpq.so.5").is_file():
            sys.exit("[失败] 归档缺少 lib/libpq.so.5。")
        (lib / ".persona-gaussdb-kit").write_text(mode)
        rc = probe(lib)
        if rc == NEEDS_ADAPTER:
            bind_private_adapter(source, lib)
            rc = probe(lib)
        if rc:
            if shutil.which("ldd"):
                subprocess.run(
                    ["ldd", str(lib / "libpq.so.5")],
                    env=dict(os.environ, LD_LIBRARY_PATH=str(lib)),
                    check=False,
                )
            sys.exit("[失败] 客户端加载或参数解析失败，未修改 .env。")
        save_config(path, original, str(lib.relative_to(root)))
    except BaseException:
        shutil.rmtree(client)
        raise
    print(f"已更新 {KEY}，接下来验证应用连接。")


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        check_client()
        sys.exit(0)
    try:
        main()
    except (OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        sys.exit(f"[失败] 离线修复失败：{exc}")
