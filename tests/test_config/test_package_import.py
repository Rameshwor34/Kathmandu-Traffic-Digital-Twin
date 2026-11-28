"""Verify that the src/ layout is importable under pytest."""

from pathlib import Path

import traffic_twin


def test_package_imports_from_src():
    package_file = Path(traffic_twin.__file__).resolve()
    assert package_file.parent.parent.name == "src"


def test_config_subpackage_imports():
    import traffic_twin.config

    assert traffic_twin.config.__name__ == "traffic_twin.config"
