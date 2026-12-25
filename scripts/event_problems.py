"""Shrink-only gate on invalid maintenance and QC records.

`scripts.validate` reports a misspelt field, a wrong value or a missing required field in
an event record as a warning, so such a record is accepted. The problems that were already
there are listed in tools/event_problems_baseline.json. This check fails on a new one and
on an entry the records no longer need (lower it with --lower-baseline), so the list can
only shrink.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

from scripts.validation.events import validate_event_ledgers
from scripts.validation.instrument import validate_instrument_ledgers
from scripts.validation.model import ValidationIssue

BASELINE = Path("tools") / "event_problems_baseline.json"
INVALID = {
    "cross_field_rule_failed",
    "invalid_allowed_value",
    "invalid_field_type",
    "invalid_pattern",
    "list_too_short",
    "missing_required_field",
    "unsupported_event_field",
}


def count_problems(issues: list[ValidationIssue]) -> dict[str, int]:
    """Return how often each file has each problem; list positions are left out.  (Flow EVP-001)"""
    keys = (f"{issue.path}: {issue.code}: {issue.message}" for issue in issues if issue.code in INVALID)
    return dict(sorted(collections.Counter(re.sub(r"\[\d+\]", "[]", key) for key in keys).items()))


def compare(current: dict[str, int], baseline: dict[str, int]) -> list[str]:
    """Return one message per new problem and per baseline entry that can go.  (Flow EVP-002)"""
    new = [f"new: {key}" for key, count in current.items() if count > baseline.get(key, 0)]
    fixed = [f"repaired, run with --lower-baseline: {key}" for key, count in baseline.items() if current.get(key, 0) < count]
    return new + fixed


def report(current: dict[str, int], path: Path, records: str, description: str | None) -> int:
    """Compare the problems with the list in a file, or lower that list; 1 when they differ.  (Flow EVP-004)"""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--lower-baseline", action="store_true", help="remove repaired problems from the list")
    args = parser.parse_args()
    baseline = json.loads(path.read_text(encoding="utf-8"))
    if args.lower_baseline:
        baseline = {key: min(count, current[key]) for key, count in baseline.items() if key in current}
        path.write_text(json.dumps(baseline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    problems = compare(current, baseline)
    print("\n".join(problems) or f"No new problems in {records} ({sum(baseline.values())} known).")
    return 1 if problems else 0


def main() -> int:
    """Compare the maintenance and QC records with the baseline.  (Flow EVP-003)"""
    instrument_ids, _, _ = validate_instrument_ledgers()
    current = count_problems(validate_event_ledgers(instrument_ids=instrument_ids).warnings)
    return report(current, BASELINE, "event records", __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
