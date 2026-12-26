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
    venv.create(root, symlinks=sys.platform != "win32")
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
    clash = report["clashes"][0]
    # On Windows pip writes the time into the command, so the two copies of shared-tool.exe can differ.
    different = [file for file in clash["different"] if not file["path"].endswith(".exe")]
    assert different == [{"path": "shared/__init__.py", "on_disk": ["beta"]}]
    assert clash["identical"] + len(clash["different"]) == 3
    assert sys.platform == "win32" or clash["identical"] == 2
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


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need extra rights")
@pytest.mark.skipif(not shutil.which("uv"), reason="uv is not installed")
def test_uv_with_links_to_its_cache(tmp_path: Path) -> None:
    root = tmp_path / "env"
    venv.create(root, symlinks=True)
    environment = {**os.environ, "UV_CACHE_DIR": str(tmp_path / "cache"), "UV_OFFLINE": "1"}
    for name in ("alpha", "beta"):
        command = ["uv", "pip", "install", "--python", str(root), "--link-mode", "symlink", "--no-index"]
        subprocess.run([*command, wheel(tmp_path, name)], check=True, capture_output=True, env=environment)
    linked = {path.name for path in root.rglob("*.dist-info/*") if path.is_symlink()}
    assert "METADATA" in linked and "RECORD" not in linked
    report = scan(root)
    assert report["packages"] == {"alpha": "1.0", "beta": "1.0"}
    assert (report["exit_code"], report["not_checked"]) == (1, [])
    assert report["clashes"][0]["damaged"] == {"alpha": 1}
