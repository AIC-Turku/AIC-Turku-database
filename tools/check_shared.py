"""Check that the shared checks in this folder were not changed in this project.

    python tools/check_shared.py

Some checks are the same in all our projects. ``shared-checks.json`` lists them, with their version.
Correct them in https://github.com/CellMigrationLab/ResearchInfrastructureAsCode, and copy the new
version from there (notes/shared-checks.md). A change made here would be lost at the next update.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
RECORD = "shared-checks.json"


def fingerprint(path: Path) -> str:
    """Return a code that changes with the text of a file, whatever ends its lines."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read_record(folder: Path) -> dict:
    """Return the version and the fingerprint of each shared file; raise ``ValueError`` if damaged."""
    try:
        record = json.loads((folder / RECORD).read_text(encoding="utf-8"))
        return {"version": int(record["version"]), "files": dict(record["files"])}
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError(
            f"{folder / RECORD}: damaged. Delete it, and copy the files again"
        ) from error


def problems(folder: Path = FOLDER) -> list[str]:
    """Return the shared files that are missing or were changed, one line each."""
    if not (folder / RECORD).is_file():
        return [f"{RECORD}: missing; it lists the shared checks"]
    try:
        files = read_record(folder)["files"]
    except ValueError as error:
        return [str(error)]
    found = []
    for name, expected in files.items():
        if not (folder / name).is_file():
            found.append(f"{name}: missing; copy it again from the shared version")
        elif fingerprint(folder / name) != expected:
            found.append(f"{name}: changed here. Correct the shared version instead, and copy it")
    return found


def main(folder: Path = FOLDER) -> int:
    """Print the problems; return 1 when there is one."""
    found = problems(folder)
    print("\n".join(found) or f"Shared checks: version {read_record(folder)['version']}, unchanged")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
