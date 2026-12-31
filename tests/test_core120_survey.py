"""Load GDAL in its own interpreter to avoid Windows DLL collisions with libsumo."""
from pathlib import Path
import subprocess
import sys


def test_survey_cases():
    cases = Path(__file__).with_name("_core120_survey_cases.py")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(cases)],
                   check=True, cwd=cases.parents[1])
