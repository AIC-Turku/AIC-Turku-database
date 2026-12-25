"""Shrink-only gate on fields of the microscope files that the schema does not have.

`scripts.validate` checks the fields listed in schema/instrument_policy.yaml, and says nothing
about any other one: a misspelt `numerical_aperture` is accepted and never shown. A field is known
when the policy or the template made from it (templates/microscope_template.yaml) has it. The
other fields that were already in use are listed in tools/instrument_fields_baseline.json. This
check fails on a new one, and on an entry the files no longer need (lower it with --lower-baseline).
"""

from __future__ import annotations

import collections
import difflib
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

from scripts.event_problems import report
from scripts.validation.io import _iter_yaml_files

BASELINE = Path("tools") / "instrument_fields_baseline.json"
POLICY = Path("schema") / "instrument_policy.yaml"
TEMPLATE = Path("templates") / "microscope_template.yaml"
INSTRUMENTS = Path("instruments")


def field_paths(node: Any, path: str = "") -> Iterator[str]:
    """Yield the path of every field, such as hardware.objectives[].magnification.  (Flow IFD-001)"""
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}" if path else str(key)
            # The names of the positions of a filter wheel or turret are free: Pos_1, Pos_2...
            here = re.sub(r"\.positions\.[^.\[]+$", ".positions.*", here)
            yield here
            yield from field_paths(value, here)
    elif isinstance(node, list):
        for value in node:
            yield from field_paths(value, f"{path}[]")


def policy_rules(node: Any) -> Iterator[dict[str, Any]]:
    """Yield every rule of the policy that describes a field.  (Flow IFD-002)"""
    if isinstance(node, dict):
        if isinstance(node.get("path"), str) and "status" in node:
            yield node
        for value in node.values():
            yield from policy_rules(value)
    elif isinstance(node, list):
        for value in node:
            yield from policy_rules(value)


def known_fields(policy: dict[str, Any], template: dict[str, Any]) -> set[str]:
    """Return the fields of the policy, their other names, their parents, and the template's.  (Flow IFD-003)"""
    known = set(field_paths(template))
    for rule in policy_rules(policy["sections"]):
        for path in (rule["path"], *rule.get("aliases", ())):
            parts = path.split(".")
            known |= {".".join(parts[:end]).removesuffix("[]") for end in range(1, len(parts) + 1)}
    return known


def unknown_fields(files: dict[str, Any], known: set[str]) -> dict[str, int]:
    """Return how often each file has each unknown field; what is below one is left out.  (Flow IFD-004)"""
    found: collections.Counter[str] = collections.Counter()
    for name, data in files.items():
        for path in field_paths(data):
            above, _, field = path.rpartition(".")
            if path in known or (above and above.removesuffix("[]") not in known):
                continue
            beside = [other.rpartition(".")[2] for other in known if other.rpartition(".")[0] == above]
            near = difflib.get_close_matches(field, sorted(beside), n=1, cutoff=0.8)
            found[f"{name}: {path}" + (f" (did you mean {near[0]}?)" if near else "")] += 1
    return dict(sorted(found.items()))


def read(path: Path) -> Any:
    """Return the content of a YAML file.  (Flow IFD-005)"""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def main() -> int:
    """Compare the microscope files with the schema and the baseline.  (Flow IFD-006)"""
    files = {path.as_posix(): read(path) for path in _iter_yaml_files(INSTRUMENTS)}
    current = unknown_fields(files, known_fields(read(POLICY), read(TEMPLATE)))
    return report(current, BASELINE, "fields of the microscope files", __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
