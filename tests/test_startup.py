import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_app_without(*names):
    env = {k: v for k, v in os.environ.items() if k not in names}
    return subprocess.run(
        [sys.executable, "-m", "app"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,  # si arranca de verdad, el timeout falla el test
    )


def test_app_refuses_to_start_without_jwt_secret():
    result = run_app_without("JWT_SECRET")

    assert result.returncode != 0
    assert "JWT_SECRET" in result.stderr.upper()
