"""Run the checks of the browser ride (viewer/ride) in Node."""

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="Node is not installed")
def test_ride():
    done = subprocess.run(
        ["node", str(Path(__file__).with_name("ride_check.mjs"))], capture_output=True, text=True, check=False, timeout=120
    )
    assert done.returncode == 0, done.stdout + done.stderr
