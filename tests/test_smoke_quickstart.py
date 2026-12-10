"""Smoke test that executes README quickstart commands verbatim."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_readme_quickstart_shell_script() -> None:
    script = REPO_ROOT / "scripts" / "smoke_readme_quickstart.sh"
    proc = subprocess.run(
        ["bash", str(script)],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHON": sys.executable},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
