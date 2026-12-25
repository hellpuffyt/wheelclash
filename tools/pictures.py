"""Makes the example environment, runs the commands below in it and draws what they print.

    python tools/pictures.py /path/to/chrome-headless-shell

The text in a picture is exactly what the commands printed. Only the colours are added, and lines
longer than 88 characters are broken, as a terminal does. Making the environment downloads about
10 MB from PyPI.
"""

import os
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent.parent
IMAGES = ROOT / "docs" / "images"
COLUMNS = 88
SETUP = ["python3 -m venv .venv", ".venv/bin/pip install tach==0.35.3", ".venv/bin/pip install dtach==0.31.2"]
STEPS = [
    ("both-installed", [], ["wheelclash .venv"]),
    (
        "after-uninstall",
        [".venv/bin/pip uninstall -y dtach"],
        [".venv/bin/pip check", "wheelclash .venv", 'echo "exit code $?"'],
    ),
]
SOCIAL = [".venv/bin/pip check", "wheelclash .venv | head -n 6"]
THEMES = {
    "light": {"back": "#f6f8fa", "text": "#1f2328", "good": "#116329", "bad": "#b42318", "dim": "#59636e"},
    "dark": {"back": "#161b22", "text": "#d7dde5", "good": "#8ddb8c", "bad": "#ff9e8f", "dim": "#9198a1"},
}


def run(command: str, folder: str) -> str:
    """What a terminal shows when the command is typed."""
    path = f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"
    environment = {**os.environ, "PATH": path, "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    done = subprocess.run(command, shell=True, cwd=folder, env=environment, capture_output=True, text=True)
    if done.stderr:
        raise SystemExit(f"unexpected result from: {command}\n{done.stdout}{done.stderr}")
    return done.stdout.rstrip("\n")


def session(commands: list[str], folder: str) -> str:
    """The commands with their output. The last echo runs together with the command before it."""
    parts, index = [], 0
    while index < len(commands):
        command = commands[index]
        follow = commands[index + 1] if index + 1 < len(commands) else ""
        if follow.startswith("echo"):
            output, _, last = run(f"{command}\n{follow}", folder).rpartition("\n")
            parts += [f"$ {command}", output, f"$ {follow}", last]
            index += 2
        else:
            parts += [f"$ {command}", run(command, folder)]
            index += 1
    return "\n".join(parts)


def rows(text: str, theme: dict[str, str]) -> list[str]:
    """One HTML line for each line on the screen."""
    lines = []
    for line in text.split("\n"):
        bad = line.startswith(("DAMAGE", "exit code")) or " is damaged: " in line
        colour = "dim" if line.startswith("$") else "bad" if bad else "good" if "Repair:" in line else "text"
        for start in range(0, max(len(line), 1), COLUMNS):
            lines.append(
                f'<span style="color:{theme[colour]}">{escape(line[start : start + COLUMNS])}</span>'
            )
    return lines


def shoot(browser: str, html: str, size: tuple[int, int], scale: int, target: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "page.html"
        page.write_text(f'<!doctype html><meta charset="utf-8">{html}', encoding="utf-8")
        options = [
            f"--screenshot={target}",
            f"--window-size={size[0]},{size[1]}",
            f"--force-device-scale-factor={scale}",
            "--hide-scrollbars",
        ]
        subprocess.run([browser, *options, page.as_uri()], check=True, capture_output=True)


def terminal(lines: list[str], theme: dict[str, str], font: int, padding: int) -> str:
    return (
        f'<pre style="margin:0;padding:{padding}px;background:{theme["back"]};color:{theme["text"]};'
        f'font:{font}px/1.5 ui-monospace,Menlo,Consolas,monospace">' + "\n".join(lines) + "</pre>"
    )


def listing(commands: list[str]) -> str:
    return "```sh\n" + "\n".join(commands) + "\n```\n"


def main() -> None:
    browser = sys.argv[1]
    notes = ["# How the pictures were made\n", (__doc__ or "").split("\n\n", 1)[1]]
    notes.append(f"The environment, in an empty folder:\n\n{listing(SETUP)}")
    with tempfile.TemporaryDirectory() as folder:
        for command in SETUP:
            run(command, folder)
        for name, before, commands in STEPS:
            for command in before:
                run(command, folder)
            text = session(commands, folder)
            print(text, end="\n\n")
            for mode, theme in THEMES.items():
                lines = rows(text, theme)
                html = f'<body style="margin:0;background:{theme["back"]}">{terminal(lines, theme, 20, 24)}'
                width = min(max(len(line) for line in text.split("\n")), COLUMNS)
                shoot(
                    browser, html, (width * 12 + 60, len(lines) * 30 + 48), 2, IMAGES / f"{name}-{mode}.png"
                )
            notes.append(f"`{name}-light.png` and `{name}-dark.png`:\n\n{listing(before + commands)}")
        social = session(SOCIAL, folder)
    dark = THEMES["dark"]
    html = (
        f'<body style="margin:0;background:{dark["back"]};color:{dark["text"]};'
        'font-family:system-ui,sans-serif"><div style="padding:48px 64px 32px">'
        '<div style="font-size:84px;font-weight:700">wheelclash</div>'
        '<div style="font-size:32px;margin-top:10px">Shows which installed Python packages overwrote or '
        "deleted each other's files</div></div>"
        '<div style="margin:0 64px;border:1px solid #3d444d;border-radius:10px;overflow:hidden">'
        + terminal(rows(social, dark), dark, 23, 24)
        + "</div>"
    )
    shoot(browser, html, (1280, 640), 1, IMAGES / "social-preview.png")
    notes.append(f"`social-preview.png`, 1280 x 640, the output below the title:\n\n{listing(SOCIAL)}")
    (IMAGES / "README.md").write_text("\n".join(notes), encoding="utf-8")


if __name__ == "__main__":
    main()
