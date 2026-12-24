"""The same story with real installers and two tiny wheels made here. Needs no network."""

import json
import os
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

import pytest
from helpers import digest

from wheelclash.scan import scan

ENTRY = "[console_scripts]\nshared-tool = shared:main\n"


def wheel(folder: Path, name: str) -> str:
    info = f"{name}-1.0.dist-info"
    files = {
        "shared/__init__.py": f"def main(): print('{name}')\n",
        "shared/same.py": "",
        f"{name}_own.py": "",
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/entry_points.txt": ENTRY,
    }
    record = "".join(f"{path},{digest(text.encode())},{len(text)}\n" for path, text in files.items())
    path = folder / f"{name}-1.0-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for file, text in {**files, f"{info}/RECORD": f"{record}{info}/RECORD,,\n"}.items():
            archive.writestr(file, text)
    return str(path)


@pytest.mark.parametrize("tool", ["pip", "uv"])
def test_install_and_uninstall(tool: str, tmp_path: Path) -> None:
    if tool == "uv" and not shutil.which("uv"):
        pytest.skip("uv is not installed")
    root = tmp_path / "env"
    venv.create(root, with_pip=False)
    python = root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    choose = ["--python", str(python)]
    run = [sys.executable, "-m", "pip", *choose] if tool == "pip" else ["uv", "pip"]
    after = [] if tool == "pip" else choose
    environment = {**os.environ, "PIP_DISABLE_PIP_VERSION_CHECK": "1", "UV_OFFLINE": "1"}

    def call(*words: str) -> None:
        subprocess.run([*run, *words], check=True, capture_output=True, env=environment)

    for name in ("alpha", "beta"):
        call("install", *after, "--no-index", "--no-deps", wheel(tmp_path, name))
    report = scan(root)
    assert report["exit_code"] == 1, json.dumps(report, indent=1)
    assert report["clashes"][0]["different"] == [{"path": "shared/__init__.py", "on_disk": ["beta"]}]
    assert report["clashes"][0]["identical"] == 2  # same.py and the script
    assert not (report["missing"] or report["changed"] or report["not_checked"])

    call("uninstall", *after, *(["-y"] if tool == "pip" else []), "beta")
    lost = scan(root)["missing"]
    assert [item["package"] for item in lost] == ["alpha"]
    assert len(lost[0]["files"]) == 3
    assert "shared/__init__.py" in lost[0]["files"]

    call(
        "install",
        *after,
        "--no-index",
        "--no-deps",
        "--force-reinstall",
        str(tmp_path / "alpha-1.0-py3-none-any.whl"),
    )
    assert scan(root)["exit_code"] == 0
