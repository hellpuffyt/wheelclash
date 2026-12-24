"""Reads the RECORD files of an environment and compares them with the disk. Never writes or imports."""

import csv
import hashlib
import os
import re
import stat
import unicodedata
from base64 import urlsafe_b64decode
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path
from typing import Any

# These tools keep their own file lists. The RECORD in their packages can differ from what they installed.
MANAGERS = {"apk", "brew", "conda", "debian", "dpkg", "portage", "rpm"}
SITES = ("lib*/python*/site-packages", "lib*/python*/dist-packages", "lib*/pypy*/site-packages")
LAYOUT = re.compile(r"/lib[^/]*/((python|pypy)[^/]*/)?(site|dist)-packages$", re.IGNORECASE)


class Unusable(Exception):
    """The environment or a RECORD cannot be read."""


Hash = tuple[str, bytes]


@dataclass
class Claim:
    """What one package says about one place on the disk."""

    row: str
    place: str
    hashes: list[Hash | None] = field(default_factory=list)
    sizes: list[str] = field(default_factory=list)


@dataclass
class Package:
    name: str
    version: str
    judged: bool = True
    claims: dict[str, Claim] = field(default_factory=dict)


def find_sites(target: Path, version: str = "") -> list[Path]:
    """The site-packages folders of an environment, a Python program or a folder with packages."""
    if target.is_file():
        folder = target.absolute().parent
        if not any((up / "pyvenv.cfg").is_file() for up in (folder, folder.parent)):
            target = Path(os.path.realpath(target))
            folder = target.parent
        version = target.name.removesuffix(".exe")
        target = folder.parent if folder.name.lower() in ("bin", "scripts") else folder
    if not target.is_dir():
        raise Unusable("no such environment")
    if target.name.lower() in ("site-packages", "dist-packages") or any(target.glob("*.dist-info")):
        return [Path(os.path.realpath(target))]
    found = [*(site for pattern in SITES for site in target.glob(pattern)), target / "Lib" / "site-packages"]
    sites = {os.path.realpath(site): site for site in found if site.is_dir()}
    versions = {site.parent.name for site in sites.values() if "." in site.parent.name}
    if len(versions) > 1:
        if version not in versions:
            raise Unusable(
                "several Python versions here, name one site-packages folder: " + ", ".join(sorted(versions))
            )
        sites = {real: site for real, site in sites.items() if site.parent.name in (version, "python3")}
    if not sites:
        raise Unusable("no site-packages folder found")
    return [Path(real) for real in sites]


def root_of(site: Path) -> str:
    """The folder that everything belonging to this site-packages folder should be in."""
    path = site.as_posix()
    return str(Path(LAYOUT.sub("", path) or "/")) if LAYOUT.search(path) else str(site)


def ignores_case(site: Path) -> bool:
    """Whether the disk treats a.py and A.py as the same file. Found without writing."""
    for name in [site, *site.iterdir()]:
        other = name.with_name(name.name.swapcase())
        if other != name:
            try:
                return os.path.samefile(name, other)
            except OSError:
                return False
    return False


def parse_hash(text: str) -> Hash | None:
    algorithm, _, value = text.partition("=")
    if algorithm not in ("sha256", "sha384", "sha512"):
        return None
    try:
        digest = urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except ValueError:
        return None
    return (algorithm, digest) if len(digest) == hashlib.new(algorithm).digest_size else None


def read_record(path: Path) -> Iterator[tuple[str, str, str]]:
    """The rows of a RECORD, without compiled caches: those are made and deleted freely."""
    try:
        with path.open(encoding="utf-8", newline="") as file:
            rows = [row for row in csv.reader(file) if row]
    except FileNotFoundError:
        raise Unusable("it has no RECORD file") from None
    except (OSError, ValueError, csv.Error):
        raise Unusable("its RECORD file cannot be read") from None
    if not rows or any(not row[0] or "\0" in row[0] for row in rows):
        raise Unusable("its RECORD file is empty or damaged")
    for row in rows:
        name, digest, size = [*row, "", ""][:3]
        # Apple's Python keeps its compiled files in another folder, not in __pycache__.
        if "__pycache__" not in re.split(r"[/\\]", name) and (digest or not name.endswith(".pyc")):
            yield name, digest, size


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def identity(info: Path) -> tuple[str, str]:
    """Name and version from METADATA, or from the folder name if that is missing."""
    head = re.split(r"\r?\n\r?\n", read_text(info / "METADATA"), maxsplit=1)[0]
    name = re.search(r"^Name:[ \t]*(\S.*?)\s*$", head, re.MULTILINE)
    version = re.search(r"^Version:[ \t]*(\S.*?)\s*$", head, re.MULTILINE)
    first, _, last = info.name.rsplit(".", 1)[0].partition("-")
    return name[1] if name else first, version[1] if version else last


def look(claims: list[Claim], shared: bool) -> tuple[str, list[bool]]:
    """The state of one place, and for each claim whether the content there is its own.

    Only shared files are read. For the rest the size is enough, because it is only a note.
    """
    place = claims[0].place
    try:
        found = os.stat(place)
        if stat.S_ISDIR(found.st_mode):
            return "missing", []
        if not stat.S_ISREG(found.st_mode):
            return "unreadable", []
        if not shared:
            sizes = claims[0].sizes
            same = not all(sizes) or str(found.st_size) in sizes
            return "present" if same else "changed", []
        wanted = [claim.hashes for claim in claims]
        if any(None in hashes for hashes in wanted):
            return "no hash", []
        digests = {}
        for algorithm in {item[0] for hashes in wanted for item in hashes if item}:
            digest = hashlib.new(algorithm)
            with open(place, "rb") as file:
                while block := file.read(1 << 20):
                    digest.update(block)
            digests[algorithm] = digest.digest()
        return "shared", [any(item and digests[item[0]] == item[1] for item in hashes) for hashes in wanted]
    except (FileNotFoundError, NotADirectoryError):
        return "missing", []
    except OSError:
        return "unreadable", []


def scan(target: Path, version: str = "", fold: bool | None = None) -> dict[str, Any]:
    """The whole report, in the form that --json prints."""
    packages: dict[str, Package] = {}
    skipped: list[dict[str, str]] = []
    notes: list[str] = []
    parents: dict[str, str] = {}

    def skip(what: str, reason: str) -> None:
        skipped.append({"what": what, "reason": reason})

    for site in find_sites(target, version):
        root = root_of(site)
        folded = ignores_case(site) if fold is None else fold

        def key(path: str, folded: bool = folded) -> str:
            return unicodedata.normalize("NFC", path).casefold() if folded else path

        inside = key(os.path.join(root, ""))
        if (Path(root) / "conda-meta").is_dir():
            skip("conda packages", "conda keeps its own file lists, see conda doctor")
        if re.search(r"(?im)^include-system-site-packages\s*=\s*true", read_text(Path(root) / "pyvenv.cfg")):
            notes.append(
                "This environment also uses the packages of its base Python. Those were not looked at."
            )
        for info in sorted(site.iterdir()):
            kind = info.suffix.lower()
            if kind == ".pth" and re.search(r"(?m)^(?!import[ \t]|#|\s*$)", read_text(info)):
                notes.append(f"{info.name} adds other folders to Python's path. Those were not looked at.")
            if info.name.startswith("~"):
                notes.append(f"{info.name} is left over from an interrupted uninstall. pip ignores it.")
            elif kind in (".egg", ".egg-info", ".egg-link"):
                skip(identity(info)[0], "installed in an old format without a RECORD file")
            elif kind == ".dist-info":
                name, release = identity(info)
                try:
                    rows = list(read_record(info / "RECORD"))
                except Unusable as problem:
                    skip(name, str(problem))
                    continue
                if re.search(r'"editable"\s*:\s*true', read_text(info / "direct_url.json")):
                    notes.append(f"{name} is an editable install. Its source folder was not looked at.")
                package = Package(name, release)
                known = packages.setdefault(re.sub(r"[-_.]+", "-", name).lower(), package)
                if known is not package:
                    known.judged = False
                    skip(name, f"recorded twice, as {known.version} and {release}: reinstall it")
                manager = read_text(info / "INSTALLER").strip().lower()
                if manager in MANAGERS:
                    known.judged = False
                    skip(name, f"managed by {manager}, which keeps its own file list")
                outside = 0
                for row, digest, size in rows:
                    folder, base = os.path.split(os.path.join(site, row))
                    if folder not in parents:
                        parents[folder] = os.path.realpath(folder)
                    place = os.path.join(parents[folder], base)
                    if base in ("", ".", "..") or not key(place).startswith(inside):
                        outside += 1
                        continue
                    claim = known.claims.setdefault(key(place), Claim(row, place))
                    claim.hashes.append(parse_hash(digest))
                    claim.sizes.append(size)
                if outside:
                    skip(name, f"{outside} of its files are outside the environment")

    return compare(target, packages, skipped, notes)


def compare(
    target: Path, packages: dict[str, Package], skipped: list[dict[str, str]], notes: list[str]
) -> dict[str, Any]:
    owners: dict[str, list[str]] = {}
    for name, package in packages.items():
        for place in package.claims:
            owners.setdefault(place, []).append(name)

    lost: dict[str, list[str]] = {}
    changed: dict[str, list[str]] = {}
    shared: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for place, names in owners.items():
        claims = [packages[name].claims[place] for name in names]
        state, mine = look(claims, len(names) > 1)
        row = claims[0].row
        if state in ("missing", "changed"):
            for name, claim in zip(names, claims, strict=True):
                if packages[name].judged:
                    (lost if state == "missing" else changed).setdefault(name, []).append(claim.row)
        elif state == "shared":
            on_disk = [packages[name].name for name, own in zip(names, mine, strict=True) if own]
            shared.setdefault(tuple(sorted(names)), []).append({"path": row, "on_disk": on_disk})
        elif state != "present":
            reason = "a shared file has no usable hash" if state == "no hash" else "a file could not be read"
            skipped.append({"what": row, "reason": reason})

    clashes = []
    for group, files in sorted(shared.items()):
        differ = sorted((f for f in files if len(f["on_disk"]) < len(group)), key=lambda f: str(f["path"]))
        shown = [packages[name].name for name in group]
        damaged = Counter(name for file in differ for name in shown if name not in file["on_disk"])
        clashes.append(
            {
                "packages": shown,
                "identical": len(files) - len(differ),
                "different": differ,
                "damaged": {name: damaged[name] for name in shown if damaged[name]},
            }
        )

    def listing(found: dict[str, list[str]]) -> list[dict[str, Any]]:
        return [
            {"package": packages[name].name, "recorded": len(packages[name].claims), "files": sorted(files)}
            for name, files in sorted(found.items())
        ]

    damage = bool(lost) or any(clash["different"] for clash in clashes)
    return {
        "environment": str(target),
        "exit_code": 1 if damage else 2 if skipped else 0,
        "damage": damage,
        "complete": not skipped,
        "packages": {package.name: package.version for _, package in sorted(packages.items())},
        "files": len(owners),
        "clashes": clashes,
        "missing": listing(lost),
        "changed": listing(changed),
        "not_checked": sorted(skipped, key=lambda item: (item["reason"], item["what"])),
        "notes": notes,
    }


def by_reason(skipped: list[dict[str, str]]) -> Iterator[tuple[str, list[str]]]:
    for reason, items in groupby(skipped, key=lambda item: item["reason"]):
        yield reason, [item["what"] for item in items]
