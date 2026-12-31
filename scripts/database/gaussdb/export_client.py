"""Stage the verified GaussDB runtime for the offline Linux x86_64 image."""
import platform
import sys
import tarfile
import zipfile
from io import BytesIO
from pathlib import Path

from repair import WHEEL, verified

if sys.platform != "linux" or platform.machine() != "x86_64":
    sys.exit("GaussDB 离线客户端仅支持 Linux x86_64")

source, target = map(Path, sys.argv[1:])
with zipfile.ZipFile(BytesIO(verified(source / WHEEL))) as wheel:
    wheel.extractall(target / "packages")

for mode in ("Centralized", "Distributed"):
    data = verified(source / f"{mode}.tar.gz")
    with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as archive:
        members = [m for m in archive if Path(m.name).parent == Path("lib") and ".so" in m.name]
        archive.extractall(target / "gaussdb" / mode, members=members, filter="data")
    lib = target / "gaussdb" / mode / "lib"
    (lib / ".persona-gaussdb-kit").write_text(mode)
