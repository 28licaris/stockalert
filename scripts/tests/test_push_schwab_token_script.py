"""Contract tests for `scripts/deploy/push_schwab_token.sh`.

Regression (2026-11-30): the box-side script ran `bin/render_env.sh` without
loading /etc/stockalert.conf, so every renewal failed with "STOCKALERT_ENV not
set" AFTER the new token was already written to SSM. This pins the order and
the shell syntax; the real run needs AWS and the box.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "deploy" / "push_schwab_token.sh"


def test_box_script_loads_the_config_before_rendering_the_env():
    text = SCRIPT.read_text()
    source = text.index("source /etc/stockalert.conf")
    render = text.index("bin/render_env.sh")
    assert source < render, "STOCKALERT_ENV / AWS_REGION must be loaded before render_env.sh runs"
    assert "set -a" in text[:render]


def test_script_is_valid_bash():
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
