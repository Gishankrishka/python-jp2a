from pathlib import Path
import tomllib
import warnings

import setuptools.build_meta as bm

import jp2a

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_metadata_and_version_sync():
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]

    assert project["version"] == jp2a.VERSION
    assert project["license"] == "MIT"
    assert project["urls"]["Homepage"].startswith("https://")
    assert project["scripts"]["jp2a"] == "jp2a.jp2a:main"
    assert all("extra ==" not in dep for dep in project["dependencies"])
    assert "opencv-python" in project["optional-dependencies"]["video"]
    assert not (REPO_ROOT / "setup.cfg").exists()


def test_build_metadata_generates_console_script_without_warnings(tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        dist_info = bm.prepare_metadata_for_build_wheel(str(tmp_path))

    relevant = [
        w for w in caught if issubclass(w.category, (UserWarning, DeprecationWarning))
    ]
    assert relevant == [], [str(w.message) for w in relevant]

    entry_points = (tmp_path / dist_info / "entry_points.txt").read_text(
        encoding="utf-8"
    )
    assert "[console_scripts]" in entry_points
    assert "jp2a = jp2a.jp2a:main" in entry_points
