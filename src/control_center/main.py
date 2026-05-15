from __future__ import annotations

import os
from pathlib import Path
import sys

from control_center.ui import ControlCenterUI


def _load_dotenv() -> None:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parents[2]

    candidates = [
        Path.cwd() / ".env",
        base_dir / ".env",
        base_dir.parent / ".env",
    ]
    env_file = next((p for p in candidates if p.exists()), None)
    if env_file is None:
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, value = raw.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def run_cli() -> None:
    _load_dotenv()
    app = ControlCenterUI()
    app.run()


if __name__ == "__main__":
    run_cli()
