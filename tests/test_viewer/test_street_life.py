"""Run the movement checks of the website's walkable squares (viewer/street/life.mjs) in Node."""

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="Node is not installed")
def test_street_life():
    done = subprocess.run(
        ["node", str(Path(__file__).with_name("street_life_check.mjs"))], capture_output=True, text=True, check=False, timeout=120
    )
    assert done.returncode == 0, done.stdout + done.stderr
