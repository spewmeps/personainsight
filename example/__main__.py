import os
import shlex
import sys
import time
from pathlib import Path

os.environ["PERSONA_DEMO"] = "1"
if __name__ == "__main__":
    started_at = time.monotonic()
    inherited = set(os.environ)
    try:
        from example.cli import run
    except ModuleNotFoundError as exc:
        if not exc.name or exc.name.startswith(("personainsight.", "example.")):
            raise
        project = Path(__file__).resolve().parents[1] / "personainsight-api"
        command = shlex.join(
            [sys.executable, "-m", "pip", "install", "-e", f"{project}[demo]"]
        )
        raise SystemExit(
            f"当前解释器 {sys.executable} 缺少模块 {exc.name}。\n"
            f"请使用 Python 3.12 或 3.13，并在该环境安装示例依赖。\n{command}"
        ) from None

    run(inherited, started_at=started_at)
