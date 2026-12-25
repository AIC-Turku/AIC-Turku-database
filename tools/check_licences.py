"""Check that every file says who owns it and how others may use it.

    python tools/check_licences.py           # this project
    python tools/check_licences.py FOLDER    # another one

The answers are in ``REUSE.toml``, a common format (https://reuse.software). The last part that fits a
file counts. This looks for files without an owner or licence, and for pictures, fonts and videos that
only got the licence of the code because nobody thought of them. It cannot know whether an answer is
true, and does not look inside notebooks or at the packages that you install.

This file works alone in any project and needs no other package. It is shared by all our projects:
https://github.com/CellMigrationLab/ResearchInfrastructureAsCode, notes/licences.md. Change it there.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10; pytest brings this package
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
LIST = "REUSE.toml"
OWNER, LICENCE = "SPDX-FileCopyrightText", "SPDX-License-Identifier"
MEDIA = set(
    ".png .jpg .jpeg .webp .gif .svg .ico .icns .bmp .tif .tiff .mp4 .mov .webm .mp3 .wav"
    " .woff .woff2 .ttf .otf .pdf .pptx".split()
)
FOR_CODE = re.compile(r"MIT|BSD|Apache|GPL|MPL|ISC", re.IGNORECASE)
UNKNOWN = "LicenseRef-Ask-First"
"""For a file whose maker is not known, or whose terms are not decided. It may not be reused."""
SELF = re.compile(r"(LICEN[CS]E|COPYING)[^/]*$|(.*/)?LICENSES/|(.*/)?REUSE\.toml$")
"""The files that hold the licences themselves."""


def project_files(root: Path) -> list[str]:
    """Return the files of the project, without those that Git ignores."""
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    # Without -z, Git writes a name such as "Jääkäri.png" in quotes and codes, and the file is not found.
    told = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8")
    if told.returncode == 0:
        names = told.stdout.split("\0")[:-1]
    else:  # a copy that is not in Git yet
        names = [path.relative_to(root).as_posix() for path in root.rglob("*")]
        names = [n for n in names if not re.search(r"(^|/)(__pycache__|\.(?!github)[^/]*)(/|$)", n)]
    return sorted(n for n in names if (root / n).is_file() and not SELF.match(n))


def pattern(text: str) -> re.Pattern:
    """Return what fits a path: ``*`` is part of one name, ``**`` also goes into folders."""
    stars = {"**": ".*", "*": "[^/]*"}
    parts = re.split(r"(\*\*|\*)", text)
    return re.compile("".join(stars[p] if p in stars else re.escape(p) for p in parts))


def fits_part(name: str, part: dict) -> bool:
    """Return whether a part of the list is about this file."""
    return any(pattern(path).fullmatch(name) for path in as_list(part["path"]))


def as_list(value: object) -> list[str]:
    """Return one text or a list of texts as a list."""
    return [str(one) for one in (value if isinstance(value, list) else [value]) if one]


def file_problems(name: str, part: dict | None) -> list[str]:
    """Return what is wrong with the owner and licence of one file."""
    if part is None:
        return [f"{name}: no part of {LIST} fits it"]
    found = [f"{name}: {LIST} gives no {key}" for key in (OWNER, LICENCE) if not part.get(key)]
    licence = " ".join(as_list(part.get(LICENCE)))
    by_name = name in as_list(part["path"])
    if Path(name).suffix.lower() in MEDIA and FOR_CODE.search(licence) and not by_name:
        found.append(
            f"{name}: has the licence of the code ({licence}). Say in {LIST} who made it and how"
            " others may use it. If the maker did choose this licence, name the file there"
        )
    return found


def read_parts(root: Path) -> list[dict]:
    """Return the parts of the list; raise ``ValueError`` when it cannot be used."""
    if not (root / LIST).is_file():
        raise ValueError(f"{LIST}: missing; it says who owns each file and how others may use it")
    try:
        parts = tomllib.loads((root / LIST).read_text(encoding="utf-8")).get("annotations")
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{LIST}: cannot be read: {error}") from error
    if not parts:
        raise ValueError(f"{LIST}: has no [[annotations]] part")
    if any(not part.get("path") for part in parts):
        raise ValueError(f"{LIST}: a part has no path")
    return parts


def unknown_files(root: Path = ROOT) -> list[str]:
    """Return the files that say to ask first."""
    found = []
    for name in project_files(root):
        fits = [part for part in read_parts(root) if fits_part(name, part)]
        if fits and UNKNOWN in as_list(fits[-1].get(LICENCE)):
            found.append(name)
    return found


def problems(root: Path = ROOT) -> list[str]:
    """Return everything that is missing or contradicts itself, one line each."""
    try:
        parts = read_parts(root)
    except ValueError as error:
        return [str(error)]
    files = project_files(root)
    fits = [{name for name in files if fits_part(name, part)} for part in parts]
    found = [] if (root / "LICENSE").is_file() else ["LICENSE: missing; GitHub shows this file"]
    for name in files:
        last = [part for part, names in zip(parts, fits, strict=True) if name in names]
        found += file_problems(name, last[-1] if last else None)
    found += [
        f"{LIST}: no file fits {', '.join(as_list(part['path']))}"
        for part, names in zip(parts, fits, strict=True)
        if not names
    ]
    used = {
        one
        for part in parts
        for text in as_list(part.get(LICENCE))
        for one in re.split(r"\s+(?:AND|OR|WITH)\s+|[()]", text)
        if one.strip()
    }
    texts = {path.stem for path in (root / "LICENSES").glob("*.txt")}
    found += [f"LICENSES/{one}.txt: missing; add the full text" for one in sorted(used - texts)]
    return found + [f"LICENSES/{one}.txt: no file has this licence" for one in sorted(texts - used)]


def main(root: Path = ROOT) -> int:
    """Print the problems, and the files that nobody may reuse yet; return 1 for a problem."""
    found = problems(root)
    print(
        "\n".join(found) or "Licences: every file has an owner and a licence, or says to ask first"
    )
    if not found and (unknown := unknown_files(root)):
        print(f"Ask first, not for reuse yet: {len(unknown)} files, such as {unknown[0]}")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT))
