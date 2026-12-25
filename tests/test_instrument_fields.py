"""A misspelt field in a microscope file is refused."""

from __future__ import annotations

import copy

import pytest

from scripts.instrument_fields import (
    INSTRUMENTS,
    POLICY,
    TEMPLATE,
    field_paths,
    known_fields,
    main,
    read,
    unknown_fields,
)

KNOWN = known_fields(read(POLICY), read(TEMPLATE))
FILES = sorted(INSTRUMENTS.glob("*.yaml"))


def places(node, path=()):
    """Every field name; the name of a filter position is free."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not path or path[-1] != "positions":
                yield (*path, key)
            yield from places(value, (*path, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from places(value, (*path, index))


def below_a_known_field(path) -> bool:
    """False for the few fields that are themselves on the list of known exceptions."""
    node: object = 0
    for step in reversed(path):
        node = [node] if isinstance(step, int) else {step: node}
    return set(field_paths(node)) <= KNOWN


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.stem)
def test_every_misspelt_field_is_found(file):
    data = read(file)
    before = unknown_fields({"f": data}, KNOWN)
    accepted = []
    for path in filter(below_a_known_field, places(data)):
        changed = copy.deepcopy(data)
        parent = changed
        for step in path[:-1]:
            parent = parent[step]
        parent[f"{path[-1]}x"] = parent.pop(path[-1])
        if unknown_fields({"f": changed}, KNOWN) == before:
            accepted.append(path)
    assert accepted == []


def test_the_message_names_the_closest_field():
    found = unknown_fields({"f": {"hardware": {"objectives": [{"numerical_apertur": 1.4}]}}}, KNOWN)
    assert found == {"f: hardware.objectives[].numerical_apertur (did you mean numerical_aperture?)": 1}


def test_position_names_are_free_and_their_fields_are_not():
    def turret(field):
        return {"hardware": {"optical_path_elements": [{"positions": {"DAPI cube": {field: "x"}}}]}}

    assert unknown_fields({"f": turret("name")}, KNOWN) == {}
    assert len(unknown_fields({"f": turret("nmae")}, KNOWN)) == 1


def test_the_real_files_match_the_list(monkeypatch):
    monkeypatch.setattr("sys.argv", ["instrument_fields"])
    assert main() == 0
