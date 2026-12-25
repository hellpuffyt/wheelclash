"""Installs real packages that share files, with pip and uv, and compares what each check says.

    python tools/real_packages.py FOLDER

FOLDER keeps the downloaded wheels (about 100 MB on a Mac with Apple silicon) and the environments.
Needs uv, and a Python with wheels for all the packages. Prints one line for each step.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

PAIRS = [
    ("tach==0.35.3", "dtach==0.31.2", "tach.cli"),
    ("opencv-python==5.1.0.95", "opencv-python-headless==5.1.0.95", "cv2"),
    ("opencv-contrib-python-headless==5.1.0.95", "opencv-python-headless==5.1.0.95", "cv2"),
    ("typer==0.21.1", "typer-slim==0.21.1", "typer"),
]


def run(*command: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(part) for part in command], capture_output=True, text=True)


def must(*command: object) -> str:
    done = run(*command)
    if done.returncode:
        raise SystemExit(f"failed: {command}\n{done.stdout}{done.stderr}")
    return done.stdout + done.stderr


def step(title: str, python: Path, module: str) -> None:
    root = python.parent.parent
    done = run(sys.executable, "-m", "wheelclash", root, "--json")
    report = json.loads(done.stdout)
    clash = []
    for item in report["clashes"]:
        winners = {n: sum(n in file["on_disk"] for file in item["different"]) for n in item["packages"]}
        numbers = f"{item['identical']} identical, {len(item['different'])} different"
        clash.append(f"{'+'.join(item['packages'])}: {numbers}, of these from {winners}")
    gone = [f"{m['package']}: {len(m['files'])} of {m['recorded']} gone" for m in report["missing"]]
    rest = {key: len(report[key]) for key in ("changed", "not_checked") if report[key]}
    checks = {
        "wheelclash": done.returncode,
        "pip check": run(python, "-m", "pip", "check").returncode,
        "uv pip check": run("uv", "pip", "check", "--python", python).returncode,
        f"import {module}": run(python, "-c", f"import {module}").returncode,
    }
    print(f"  {title}: {'; '.join(clash + gone) or 'nothing shared, nothing gone'} {rest or ''}")
    print(f"    exit codes: {checks}", flush=True)


def main() -> None:
    folder = Path(sys.argv[1]).resolve()
    wheels = folder / "wheels"
    os.environ.update(PIP_DISABLE_PIP_VERSION_CHECK="1", UV_CACHE_DIR=str(folder / "uv-cache"))
    for one, two, _ in PAIRS:
        for name in (one, two):
            must(sys.executable, "-m", "pip", "download", "-q", "--only-binary=:all:", "-d", wheels, name)
    print(
        must("uv", "--version").strip(), "/", must(sys.executable, "-m", "pip", "--version").split(" from")[0]
    )
    offline = ("--no-index", "--find-links", wheels)
    for one, two, module in PAIRS:
        for tool in ("pip", "uv"):
            for first, second in ((one, two), (two, one)):
                root = folder / f"env-{tool}-{first.split('=')[0]}-first"
                must(sys.executable, "-m", "venv", "--clear", root)
                python = root / "bin" / "python"
                print(f"{tool}: {first}, then {second}")
                if tool == "pip":
                    install = (python, "-m", "pip", "install", *offline)
                    remove = (python, "-m", "pip", "uninstall", "-y")
                else:
                    install = ("uv", "pip", "install", "--python", python, *offline)
                    install = (*install, "--preview-features", "detect-module-conflicts")
                    remove = ("uv", "pip", "uninstall", "--python", python)
                must(*install, first)
                said = must(*install, second)
                if tool == "uv":
                    print(f"  uv warned while adding the second: {'more than one package' in said}")
                step("both installed", python, module)
                must(*remove, second.split("=")[0])
                step(f"{second.split('=')[0]} uninstalled", python, module)
                must(*install, "--force-reinstall", "--no-deps", first)
                step(f"{first.split('=')[0]} reinstalled", python, module)
        root = folder / "env-uv-together"
        must("uv", "venv", "-q", "--clear", "--seed", "--python", sys.executable, root)
        install = ("uv", "pip", "install", "--python", root / "bin" / "python", *offline)
        said = must(*install, "--preview-features", "detect-module-conflicts", one, two)
        print(
            f"uv: both in one command\n  uv said: {[line for line in said.splitlines() if 'warning' in line]}"
        )
        step("both installed", root / "bin" / "python", module)


if __name__ == "__main__":
    main()
