"""Shrink-only gate on duplicated and oversized code in scripts/.

Runs MorphoBricks' G5 scanners (identical function bodies, repeated token runs) and its
code-size rules (file and function length, parameter count), vendored unchanged in
tools/gates/. Findings that already exist are listed, with their size, in
tools/code_gates_baseline.json. The check fails on a new finding, on a larger one, and on
a baseline entry the code no longer needs (lower it with --lower-baseline), so the list
can only shrink.

The data-flow map (scripts/dataflow_map.py) adds one finding per dead end: a function,
method or class whose readers never lead to a command CI or the README runs, or to a
script a page loads. Code read only by its tests is a dead end too.

Token-run sizes can depend on how the running Python tokenizes f-strings (3.12 changed it);
today the baseline is the same on 3.10 to 3.13. CI's Python is the one that counts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tools" / "code_gates_baseline.json"
SCANNED = ROOT / "scripts"

sys.path.insert(0, str(ROOT / "tools" / "gates"))
import code_rules  # noqa: E402  (vendored, not a package)
import scan  # noqa: E402


def findings(sources: dict[str, str]) -> dict[str, int]:
    """Return each finding's stable key and size for sources given as {relative path: text}.  (Flow CG-001)"""
    found: dict[str, int] = {}

    def record(key: str, size: int) -> None:
        """(Flow CG-002)"""
        found[key] = max(found.get(key, 0), size)

    units = [scan.Unit(name=path, text=text, module=path[:-3].replace("/", ".")) for path, text in sorted(sources.items())]
    for finding in scan.body_clones(units) + scan.token_clones(units):
        record(finding.key, finding.size)
    for path, text in sorted(sources.items()):
        for problem in code_rules.check_source(text, path):
            record(*code_rules.baseline_key(problem))
    return found


def dead_end_findings(root: Path = ROOT) -> dict[str, int]:
    """Return one finding per function no entry or consumer reaches.  (Flow CG-007)"""
    from scripts.dataflow_map import build
    from scripts.dataflow.graph import dead_ends

    return {f"DF {node.path}::{node.key.rsplit(':', 1)[1]}: dead end": 0 for node in dead_ends(build(root))}


def compare(current: dict[str, int], baseline: dict[str, int]) -> list[str]:
    """Return one message per finding that is new or grew, or per baseline entry that can shrink.  (Flow CG-003)"""
    problems = []
    for key, size in sorted(current.items()):
        if key not in baseline:
            problems.append(f"new ({size}): {key}")
        elif size > baseline[key]:
            problems.append(f"grew from {baseline[key]} to {size}: {key}")
    for key, size in sorted(baseline.items()):
        if current.get(key, 0) < size:
            problems.append(f"fixed or smaller, run with --lower-baseline: {key}")
    return problems


def lowered(current: dict[str, int], baseline: dict[str, int]) -> dict[str, int]:
    """Return the baseline lowered to the current code; it never gains or raises an entry.  (Flow CG-004)"""
    return {key: min(size, current[key]) for key, size in sorted(baseline.items()) if key in current}


def _scanned_sources() -> dict[str, str]:
    """(Flow CG-005)"""
    return {
        path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(SCANNED.rglob("*.py"))
        if "__pycache__" not in path.parts
    }


def main(argv: list[str] | None = None) -> int:
    """(Flow CG-006)"""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--lower-baseline", action="store_true", help="drop fixed entries and lower shrunk ones")
    action.add_argument("--write-baseline", action="store_true", help="record every current finding (explicit reset)")
    args = parser.parse_args(argv)

    current = findings(_scanned_sources()) | dead_end_findings()
    if args.write_baseline or args.lower_baseline:
        if args.write_baseline:
            baseline = current
        else:
            baseline = lowered(current, json.loads(BASELINE.read_text(encoding="utf-8")))
        BASELINE.write_text(json.dumps(dict(sorted(baseline.items())), indent=1) + "\n", encoding="utf-8")
        print(f"Wrote {BASELINE.relative_to(ROOT)} ({len(baseline)} entries)")
        return 0

    if not BASELINE.is_file():
        print(f"{BASELINE.relative_to(ROOT)} is missing; create it with --write-baseline", file=sys.stderr)
        return 1
    problems = compare(current, json.loads(BASELINE.read_text(encoding="utf-8")))
    for problem in problems:
        print(problem)
    print(f"code gates: {len(current)} findings, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
