"""Command line: python -m wheelclash [ENVIRONMENT] [--json]"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from wheelclash import __version__
from wheelclash.scan import Unusable, by_reason, scan

SHOWN = 5


def safe(text: object) -> str:
    """Text from packages, with everything that could steer a terminal made visible."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in str(text))


def count(number: int, thing: str) -> str:
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def shorten(items: list[str]) -> list[str]:
    more = len(items) - SHOWN
    return items if more <= 1 else [*items[:SHOWN], f"and {more} more"]


def render(report: dict[str, Any]) -> str:
    versions = report["packages"]
    looked = f"{count(len(versions), 'package')}, {count(report['files'], 'file')}"
    if report["damage"]:
        first = "DAMAGE FOUND"
    elif report["complete"]:
        first = "No damage found"
    else:
        first = "NOT FULLY CHECKED, no damage found in the rest"
    lines = [f"{first} in {report['environment']} ({looked})"]
    if report["damage"] and not report["complete"]:
        lines.append("Some things could not be checked, see the end.")

    for clash in report["clashes"]:
        names, different = clash["packages"], clash["different"]
        if not different:
            continue
        title = " and ".join(f"{name} {versions[name]}" for name in names)
        lines += ["", f"{title} installed the same {count(clash['identical'] + len(different), 'file')}"]
        lines.append(f"  {clash['identical']} identical, {len(different)} different. Now on disk:")
        rows = [f"{file['path']}  from {' and '.join(file['on_disk']) or 'nobody'}" for file in different]
        lines += [f"    {row}" for row in shorten(rows)]
        for name, number in clash["damaged"].items():
            lines.append(f"  {name} is damaged: {number} of these files are not its own.")
        lines.append("  Repair: keep one, uninstall the rest, then reinstall the one you keep.")
        lines.append("  Only one copy of each file can be there, so they cannot all be complete.")

    for item in report["missing"]:
        name, files = item["package"], item["files"]
        lines += [
            "",
            f"{name} {versions[name]} is damaged: {len(files)} of its {item['recorded']} files are gone",
        ]
        lines += [f"    {file}" for file in shorten(files)]
        if others := item["also_claimed_by"]:
            lines.append(f"  {' and '.join(others)} should have some of the same files. Repair: keep one,")
            lines.append("  uninstall the rest, then reinstall the one you keep.")
        else:
            lines.append(f"  Repair: reinstall {name} (with pip: --force-reinstall --no-deps).")
    if report["missing"]:
        lines += ["", "Gone means deleted by hand or by uninstalling a package with the same files."]

    notes = [
        f"{' and '.join(clash['packages'])} share {count(clash['identical'], 'identical file')}. "
        "Uninstalling one deletes them for the rest."
        for clash in report["clashes"]
        if not clash["different"]
    ]
    if ignored := report["ignored"]:
        notes.append(
            f"Ignored as you asked: {len(ignored)} overwritten or gone: {', '.join(shorten(ignored))}"
        )
    for item in report["changed"]:
        notes.append(
            f"{item['package']}: {count(len(item['files']), 'file')} changed size since the install, "
            f"and no other package claims them: {', '.join(shorten(item['files']))}"
        )
    for heading, texts in (
        ("Notes, not damage:", notes + report["notes"]),
        (
            "Not checked:",
            [f"{', '.join(shorten(what))}: {reason}" for reason, what in by_reason(report["not_checked"])],
        ),
    ):
        if texts:
            lines += ["", heading, *(f"  {text}" for text in texts)]
    return "\n".join(safe(line) for line in lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wheelclash",
        description="Shows which installed Python packages overwrote or deleted each other's files.",
        epilog="Exit codes: 0 no damage and everything checked, 1 damage, 2 something could not be checked.",
    )
    parser.add_argument(
        "environment",
        nargs="?",
        help="a virtual environment, its Python program, or a site-packages folder (default: the active one)",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="PATTERN",
        help="do not count damage to files whose RECORD path matches, such as 'tests/*' (repeatable)",
    )
    parser.add_argument("--json", action="store_true", help="print the whole report as JSON")
    parser.add_argument("--version", action="version", version=f"wheelclash {__version__}")
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    target = (
        options.environment or os.environ.get("VIRTUAL_ENV") or os.environ.get("CONDA_PREFIX") or sys.prefix
    )
    own = f"python{sys.version_info[0]}.{sys.version_info[1]}" if target == sys.prefix else ""
    try:
        report = scan(Path(target), own, ignore=options.ignore)
        text = json.dumps(report, indent=2) if options.json else render(report)
        print(text, flush=True)
    except BrokenPipeError:
        # The reader, such as head, has enough. Without this Python complains again while closing.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except Unusable as problem:
        print(f"wheelclash: {safe(target)}: {safe(problem)}", file=sys.stderr)
        return 2
    except Exception as problem:  # A crash must not end with 1, which means damage.
        print(f"wheelclash: could not finish: {safe(repr(problem))}", file=sys.stderr)
        return 2
    return int(report["exit_code"])
