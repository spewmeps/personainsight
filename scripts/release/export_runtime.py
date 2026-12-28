"""Copy only locked production distributions from the trusted offline build venv."""
import platform
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement

expected = Path(".python-version").read_text().strip()
if platform.python_version() != expected:
    raise SystemExit(f"Expected Python {expected} in .venv, found {platform.python_version()}")

target = Path(sys.argv[1])
for line in Path("personainsight-api/requirements.lock").read_text().splitlines():
    if not line or line.startswith((" ", "#")):
        continue
    requirement = Requirement(line.rstrip(" \\"))
    if requirement.marker and not requirement.marker.evaluate():
        continue
    package = distribution(requirement.name)
    if package.version not in requirement.specifier or not package.files:
        raise SystemExit(f"Environment mismatch: {requirement.name}")
    for file in package.files:
        if ".." in file.parts or file.is_absolute() or "__pycache__" in file.parts:
            continue
        dest = target / file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(package.locate_file(file), dest)
