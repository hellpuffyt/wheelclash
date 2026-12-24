"""Builds small environments on the disk, the way an installer would."""

import hashlib
import os
import sys
from base64 import urlsafe_b64encode
from pathlib import Path

VERSION = f"python{sys.version_info[0]}.{sys.version_info[1]}"


def digest(content: bytes, algorithm: str = "sha256") -> str:
    value = urlsafe_b64encode(hashlib.new(algorithm, content).digest()).decode().rstrip("=")
    return f"{algorithm}={value}"


class Env:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.site = root / "lib" / "python3.12" / "site-packages"
        self.site.mkdir(parents=True)
        (root / "pyvenv.cfg").write_text("home = /usr/bin\n")

    def install(self, name: str, files: dict[str, str], version: str = "1.0", installer: str = "pip") -> Path:
        """Writes the files over whatever is there, as pip and uv do, and a RECORD."""
        info = self.site / f"{name}-{version}.dist-info"
        info.mkdir()
        texts = {
            **files,
            f"{info.name}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\nName: no\n",
            f"{info.name}/INSTALLER": f"{installer}\n",
        }
        rows = []
        for path, text in texts.items():
            place = Path(os.path.normpath(self.site / path))
            place.parent.mkdir(parents=True, exist_ok=True)
            place.write_bytes(text.encode())
            quoted = f'"{path}"' if "," in path else path
            rows.append(f"{quoted},{digest(text.encode())},{len(text.encode())}")
        rows += [f"{name}/__pycache__/x.cpython-312.pyc,,", f"{info.name}/RECORD,,"]
        (info / "RECORD").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="")
        return info

    def uninstall(self, name: str) -> None:
        """Deletes every file in the RECORD, whoever else claims it."""
        info = next(self.site.glob(f"{name}-*.dist-info"))
        for row in (info / "RECORD").read_text(encoding="utf-8").splitlines():
            (self.site / row.split(",")[0]).unlink(missing_ok=True)
        info.rmdir()
