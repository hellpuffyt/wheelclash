"""Breaks a copy of the program on purpose, one rule at a time, and fails if the tests do not notice.

    python tools/faults.py [FIRST [LAST]]

FIRST and LAST select faults by number, to run the list in parts.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
UNBROKEN = ("cli.py", "SHOWN = 5", "SHOWN = 5", "nothing")
FAULTS = [
    # file, original, broken, what the fault means
    (
        "scan.py",
        'if len(f["on_disk"]) < len(group)',
        'if not f["on_disk"]',
        "an overwritten file is not reported",
    ),
    (
        "scan.py",
        "digests[item[0]] == item[1]",
        "digests[item[0]] != item[1]",
        "the loser is named as the winner",
    ),
    ("scan.py", "digests[item[0]] == item[1]", "True", "different contents look identical"),
    (
        "scan.py",
        'return "missing", []\n    except OSError',
        'return "present", []\n    except OSError',
        "gone files are not seen",
    ),
    ("scan.py", "damage = bool(lost) or ", "damage = ", "gone files are not damage"),
    (
        "scan.py",
        'or any(clash["different"] for clash in clashes)',
        "or bool(clashes)",
        "identical files are damage",
    ),
    (
        "scan.py",
        "damage = bool(lost)",
        "damage = bool(lost or changed)",
        "a changed file of one owner is damage",
    ),
    (
        "scan.py",
        "1 if damage else 2 if skipped else 0",
        "2 if skipped else 1 if damage else 0",
        "damage is hidden by exit code 2",
    ),
    (
        "scan.py",
        "1 if damage else 2 if skipped else 0",
        "1 if damage else 0",
        "unchecked packages end with 0",
    ),
    (
        "scan.py",
        "if stat.S_ISDIR(found.st_mode):",
        "if False:",
        "a folder in the place of a file is not a gone file",
    ),
    ("scan.py", "if not stat.S_ISREG(found.st_mode):", "if False:", "a pipe is opened"),
    (
        "scan.py",
        "if any(None in hashes for hashes in wanted):",
        "if False:",
        "a file without a hash is judged",
    ),
    ("scan.py", '("sha256", "sha384", "sha512")', '("sha256",)', "other hashes of the standard are unknown"),
    (
        "scan.py",
        "if len(digest) == hashlib.new(algorithm).digest_size else None",
        "",
        "a damaged hash counts",
    ),
    ("scan.py", 'if "__pycache__" not in re.split(r"[/\\\\]", name) and', "if", "deleted caches are damage"),
    (
        "scan.py",
        '(digest or not name.endswith((".pyc", "/")))',
        "True",
        "compiled files elsewhere are outside",
    ),
    (
        "scan.py",
        '(digest or not name.endswith((".pyc", "/")))',
        'not name.endswith(".pyc")',
        "a shipped .pyc is ignored",
    ),
    (
        "scan.py",
        "casefold() if folded else path",
        "casefold() if False else path",
        "Crypto and crypto are two places",
    ),
    ("scan.py", "casefold() if folded else path", "casefold()", "Crypto and crypto are always one place"),
    (
        "scan.py",
        "folded = ignores_case(site) if fold is None else fold",
        "folded = not ignores_case(site) if fold is None else fold",
        "the disk's answer about case is reversed",
    ),
    ("scan.py", "if not key(path).startswith(inside):", "if False:", "outside paths are looked up first"),
    (
        "scan.py",
        "if not key(place).startswith(inside):",
        "if False:",
        "a linked folder that leads out is followed",
    ),
    (
        "scan.py",
        'inside = key(os.path.join(root, ""))',
        "inside = key(root)",
        "a neighbour with a longer name is inside",
    ),
    (
        "scan.py",
        "parents[folder] = os.path.realpath(folder)",
        "parents[folder] = os.path.normpath(folder)",
        "a linked folder leads outside",
    ),
    (
        "scan.py",
        "sites = {os.path.realpath(site): site for",
        "sites = {str(site): site for",
        "lib64 is counted twice",
    ),
    (
        "scan.py",
        'known.judged = False\n                    skip(name, f"recorded twice',
        'skip(name, f"recorded twice',
        "a stale record makes damage",
    ),
    (
        "scan.py",
        'known.judged = False\n                    skip(name, f"managed',
        'skip(name, f"managed',
        "conda's own changes are damage",
    ),
    ("scan.py", 're.sub(r"[-_.]+", "-", name).lower()', "name", "one_x and One.X are two projects"),
    (
        "scan.py",
        'if (Path(root) / "conda-meta").is_dir():',
        "if False:",
        "a conda environment is called complete",
    ),
    ("scan.py", "if len(versions) > 1:", "if False:", "two Python versions are mixed"),
    ("scan.py", 'if info.name.startswith("~"):', "if False:", "pip's leftovers count as packages"),
    (
        "scan.py",
        'elif kind in (".egg", ".egg-info", ".egg-link"):',
        "elif False:",
        "old formats are passed over in silence",
    ),
    (
        "scan.py",
        'raise Unusable("it has no RECORD file") from None',
        "return",
        "a missing RECORD is passed over",
    ),
    ("scan.py", "if not rows or any(", "if any(", "an empty RECORD is passed over"),
    ("scan.py", "if outside:", "if False:", "files outside are not mentioned"),
    ("cli.py", "c if c.isprintable() else", "c if True else", "package names can steer the terminal"),
    (
        "cli.py",
        'print(f"wheelclash: could not finish: {safe(repr(problem))}", file=sys.stderr)\n        return 2',
        "raise",
        "a crash ends with 1",
    ),
    ("cli.py", 'os.environ.get("VIRTUAL_ENV") or ', "", "the active environment is ignored"),
    ("cli.py", "except BrokenPipeError:", "except ZeroDivisionError:", "a closed pipe is a failure"),
    (
        "cli.py",
        "json.dumps(report, indent=2)",
        "json.dumps(report, indent=2, ensure_ascii=False)",
        "JSON contains control characters",
    ),
    ("scan.py", "if not stat.S_ISREG(path.stat().st_mode):", "if False:", "a pipe in the metadata blocks"),
    ("scan.py", ".is_relative_to(inside)", ".is_absolute()", "metadata links show outside files"),
    ("scan.py", "raise Outside(", "raise Unusable(", "uv's links to its cache are a problem"),
    (
        "scan.py",
        '[path.parent.name, "RECORD"] for',
        '[path.parent.name, "RECORD"] or True for',
        "a cut RECORD is fine",
    ),
    ("scan.py", 'encoding="utf-8-sig"', 'encoding="utf-8"', "a byte order mark is part of a name"),
    (
        "scan.py",
        'return "missing" if promised else "present", []',
        'return "missing", []',
        "folder rows are gone files",
    ),
    ("scan.py", "if damaged and any(", "if False and any(", "--ignore does nothing"),
    (
        "scan.py",
        "normpath(claim.row), pattern",
        "claim.row, pattern",
        "--ignore goes by the spelling of a path",
    ),
    (
        "scan.py",
        "fnmatchcase(normpath(claim.row), pattern) for claim",
        "True for claim",
        "--ignore hides all damage",
    ),
    (
        "cli.py",
        'if others := item["also_claimed_by"]:',
        "if others := []:",
        "two owners of a gone file each get reinstalled",
    ),
]


def main() -> int:
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    last = int(sys.argv[2]) if len(sys.argv) > 2 else len(FAULTS)
    missed = 0
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "src"
        environment = {**os.environ, "PYTHONPATH": str(source), "PYTHONDONTWRITEBYTECODE": "1"}
        for number, (name, original, broken, meaning) in enumerate([UNBROKEN, *FAULTS]):
            text = (ROOT / "src" / "wheelclash" / name).read_text(encoding="utf-8")
            if text.count(original) != 1:
                raise SystemExit(f"fault {number}: the original text is not there exactly once: {original}")
            if number and not first <= number <= last:
                continue
            shutil.rmtree(source, ignore_errors=True)
            shutil.copytree(ROOT / "src", source, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
            (source / "wheelclash" / name).write_text(text.replace(original, broken), encoding="utf-8")
            command = [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-x",
                "-p",
                "no:cacheprovider",
                str(ROOT / "tests"),
            ]
            command += ["--ignore", str(ROOT / "tests" / "test_installers.py"), "--rootdir", folder]
            try:
                done = subprocess.run(
                    command, env=environment, cwd=folder, capture_output=True, text=True, timeout=60
                )
                code, output = done.returncode, done.stdout
            except subprocess.TimeoutExpired:
                code, output = 1, "FAILED: the program hangs"
            if code not in (0, 1) or (code == 1 and "FAILED" not in output):
                raise SystemExit(f"fault {number}: the tests did not run\n{output}")
            if number == 0:
                if code:
                    raise SystemExit(f"the tests fail without a fault\n{output}")
                continue
            missed += code == 0
            print(f"{number:2} {'noticed' if code else 'MISSED '} {meaning}", flush=True)
    return int(missed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
