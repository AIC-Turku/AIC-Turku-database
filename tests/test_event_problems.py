"""The list of invalid maintenance and QC records may only shrink."""

from __future__ import annotations

import json

from scripts.event_problems import BASELINE, compare, count_problems, main
from scripts.validation.model import ValidationIssue


def issue(code: str, path: str = "qc/a.yaml:performed[0].details") -> ValidationIssue:
    return ValidationIssue(code=code, path=path, message="Missing required field 'performed[].details'.")


def test_repeated_problems_in_one_list_are_counted():
    found = count_problems([issue("missing_required_field"), issue("missing_required_field", "qc/a.yaml:performed[3].details")])
    assert list(found.values()) == [2]


def test_findings_that_are_not_invalid_records_are_left_out():
    assert count_problems([issue("vocab_synonym_used")]) == {}


def test_a_new_or_repeated_problem_is_reported():
    assert compare({"a": 1}, {}) == ["new: a"]
    assert compare({"a": 2}, {"a": 1}) == ["new: a"]


def test_a_known_problem_is_accepted_and_a_repaired_one_must_leave_the_list():
    assert compare({"a": 1}, {"a": 1}) == []
    assert compare({}, {"a": 1})[0].startswith("repaired")


def test_the_real_records_match_the_list(monkeypatch):
    monkeypatch.setattr("sys.argv", ["event_problems"])
    assert json.loads(BASELINE.read_text(encoding="utf-8"))
    assert main() == 0
