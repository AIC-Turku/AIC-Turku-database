"""Virtual-microscope payload assembly.

This module owns the downstream virtual-microscope projection generated from
canonical light-path DTOs.

Responsibilities:
- generate_virtual_microscope_payload()
- canonical DTO + derived virtual_microscope projection assembly
- runtime stage/source/detector/splitter projection
- route catalog projection

Non-responsibilities:
- canonical YAML parsing implementation
- legacy light-path import
- validation diagnostics
- route graph construction
- selected_execution construction
- spectral operation derivation
"""

from __future__ import annotations

import json
from typing import Any

from scripts.display_labels import VocabLookup
from scripts.lightpath.model import (
    _clean_identifier,
    _normalize_routes,
    _resolve_route_label,
    set_active_vocab,
    get_active_vocab,
)
from scripts.lightpath.parse_canonical import (
    canonicalize_light_path_model,
    parse_strict_canonical_light_path_model,
)
from scripts.lightpath.route_graph import (
    resolve_routes,
    _collect_route_owned_splitters,
    calculate_valid_paths,
)
from scripts.lightpath.spectral_ops import (
    _candidate_terminals_for_routes,
    _cube_mechanism_payload,
    _infer_default_terminals,
    _mechanism_payload,
    _resolve_target_ids,
    _splitter_payload,
    _terminal_payload_from_endpoint,
)


def _json_clone(value: Any) -> Any:
    """Return a JSON-compatible deep copy matching the monolith behavior."""
    return json.loads(json.dumps(value))


def _is_missing_vocab_label(value: Any) -> bool:
    return isinstance(value, str) and "missing vocabulary translation" in value.lower()


def _normalize_splitter_runtime_contract(splitter_payload: dict[str, Any]) -> None:
    branches = [b for b in (splitter_payload.get("branches") or []) if isinstance(b, dict)]
    for index, branch in enumerate(branches, start=1):
        branch_id = _clean_identifier(branch.get("id") or branch.get("branch_id"))
        if branch_id:
            branch["id"] = branch_id
            branch["branch_id"] = branch_id
        label_candidates = [
            branch.get("label"),
            branch.get("name"),
            branch.get("display_label"),
        ]
        targets = branch.get("target_ids") if isinstance(branch.get("target_ids"), list) else []
        if targets and not any(isinstance(v, str) and v.strip() for v in label_candidates):
            label_candidates.extend(targets)
        component = branch.get("component") if isinstance(branch.get("component"), dict) else {}
        label_candidates.extend([component.get("display_label"), component.get("label"), component.get("name")])
        label = next((str(v).strip() for v in label_candidates if isinstance(v, str) and v.strip() and not _is_missing_vocab_label(v)), "")
        branch["label"] = label or branch_id or f"Branch {index}"

    splitter_payload["branches"] = branches
    branch_ids = [b.get("id") for b in branches if b.get("id")]
    authored_default = _clean_identifier(splitter_payload.get("default_branch_id"))
    if authored_default and authored_default in branch_ids:
        splitter_payload["default_branch_id"] = authored_default
        splitter_payload["selected_branch_id"] = authored_default
        splitter_payload["selected_branch_ids"] = [authored_default]
        splitter_payload["branch_selection_default_source"] = "authored"
        splitter_payload.pop("auto_defaulted_branch_selection", None)
        splitter_payload.pop("auto_defaulted_branch_id", None)
    elif splitter_payload.get("branch_selection_required") and branch_ids:
        selected_branch_id = next((b.get("id") for b in branches if b.get("target_ids")), None) or branch_ids[0]
        splitter_payload["default_branch_id"] = selected_branch_id
        splitter_payload["selected_branch_id"] = selected_branch_id
        splitter_payload["selected_branch_ids"] = [selected_branch_id]
        splitter_payload["auto_defaulted_branch_selection"] = True
        splitter_payload["auto_defaulted_branch_id"] = selected_branch_id
        splitter_payload["branch_selection_default_source"] = "runtime_projection_first_targeted_branch"


def generate_virtual_microscope_payload(
    instrument_dict: dict,
    *,
    include_inferred_terminals: bool = False,
    vocab: VocabLookup | None = None,
    compatibility_mode: bool = False,
) -> dict:
    """Build the authoritative canonical DTO plus explicit downstream projections.

    Top-level DTO fields are the canonical contract consumed across the
    repository:
    - sources
    - optical_path_elements
    - endpoints
    - hardware_inventory / hardware_index_map
    - route_hardware_usage
    - light_paths

    Runtime/UI convenience structures remain available only under
    projections.virtual_microscope, so legacy-style stage buckets and splitter
    renderables are clearly derived adapters rather than co-equal topology truth.
    """
    previous_vocab = get_active_vocab()
    set_active_vocab(vocab)

    try:
        return _generate_virtual_microscope_payload_inner(
            instrument_dict,
            include_inferred_terminals=include_inferred_terminals,
            compatibility_mode=compatibility_mode,
        )
    finally:
        set_active_vocab(previous_vocab)


def _generate_virtual_microscope_payload_inner(
    instrument_dict: dict,
    *,
    include_inferred_terminals: bool = False,
    compatibility_mode: bool = False,
) -> dict:
    """Inner implementation; caller is responsible for active vocab context."""
    parser_input = instrument_dict if isinstance(instrument_dict, dict) else {}

    canonical = (
        canonicalize_light_path_model(parser_input)
        if compatibility_mode
        else parse_strict_canonical_light_path_model(parser_input)
    )

    sources = canonical["sources"]
    elements = canonical["optical_path_elements"]
    endpoints = canonical["endpoints"]
    raw_light_paths = canonical["light_paths"]

    hardware_inventory, hardware_index_map, light_paths, route_hardware_usage = resolve_routes(
        sources, elements, endpoints, raw_light_paths
    )

    stage_mappings: dict[str, list[dict[str, Any]]] = {
        "excitation": [],
        "dichroic": [],
        "emission": [],
        "cube": [],
        "analyzer": [],
    }
    prefix_mappings = {
        "excitation": "exc",
        "dichroic": "dichroic",
        "emission": "em",
        "cube": "cube",
        "analyzer": "analyzer",
    }

    payload: dict[str, Any] = {
        "dto_schema": "light_paths_v2",
        "metadata": {
            "wavelength_grid": {
                "min_nm": 350,
                "max_nm": 1700,
                "step_nm": 2,
            },
            "yaml_source_of_truth": True,
            "topology_contract": (
                "schema -> validator -> canonical dto -> derived adapters -> consumers"
            ),
            "authoritative_contract": "canonical_v2_only",
            "selected_execution_contract": "light_paths[].selected_execution",
            "topology_truth": "light_paths",
            "hardware_contract": "hardware_inventory",
            "primary_rendering_contract": {
                "routes": "light_paths",
                "hardware_inventory": "hardware_inventory",
                "hardware_index_map": "hardware_index_map",
                "route_hardware_usage": "route_hardware_usage",
                "graph_fields": ["graph_nodes", "graph_edges"],
            },
            "graph_incomplete": False,
        },
        "sources": _json_clone(sources),
        "optical_path_elements": _json_clone(elements),
        "endpoints": _json_clone(endpoints),
        "hardware_inventory": _json_clone(hardware_inventory),
        "hardware_index_map": _json_clone(hardware_index_map),
        "route_hardware_usage": _json_clone(route_hardware_usage),
        "light_paths": _json_clone(light_paths),

        # Derived runtime adapter fields.
        "terminals": [],
        "stages": {
            "excitation": [],
            "dichroic": [],
            "emission": [],
            "cube": [],
        },
        "splitters": [],
        "valid_paths": [],
        "available_routes": [
            {
                "id": route["id"],
                "label": _resolve_route_label(route.get("route_type") or route["id"]),
                "route_type": route.get("route_type") or route["id"],
            }
            for route in light_paths
        ],
        "default_route": light_paths[0]["id"] if light_paths else None,
    }

    def terminal_from_endpoint(endpoint: dict[str, Any], index: int) -> dict[str, Any]:
        payload_row = _terminal_payload_from_endpoint(index, endpoint)

        modalities = _normalize_routes(endpoint.get("routes"))
        if modalities:
            payload_row["routes"] = modalities
            payload_row["path"] = modalities[0]

        return payload_row

    for idx, endpoint in enumerate(endpoints, start=1):
        payload["terminals"].append(terminal_from_endpoint(endpoint, idx))

    if include_inferred_terminals:
        _infer_default_terminals(
            instrument_dict,
            payload["splitters"],
            payload["terminals"],
        )
        payload["metadata"]["uses_inferred_terminals"] = True

    payload["metadata"]["graph_incomplete"] = (
        len(payload["terminals"]) == 0
        or any(
            not branch.get("target_ids")
            for splitter in payload["splitters"]
            if isinstance(splitter, dict)
            for branch in splitter.get("branches", [])
            if isinstance(branch, dict)
        )
    )

    derived_route_splitters = _collect_route_owned_splitters(
        light_paths,
        elements,
        endpoints,
    )

    def splitter_payload_from_legacy_element(
        element: dict[str, Any],
        index: int,
    ) -> dict[str, Any]:
        routes = _normalize_routes(element.get("routes"))
        candidate_terminals = _candidate_terminals_for_routes(
            payload["terminals"],
            routes,
        )
        raw_splitter: dict[str, Any] = {
            "name": element.get("name")
            or element.get("display_label")
            or f"Splitter {index + 1}",
            "path": routes[0] if routes else element.get("path"),
            "routes": routes,
            "selection_mode": element.get("selection_mode"),
            "default_branch_id": element.get("default_branch_id"),
            "dichroic": (
                element.get("dichroic")
                if isinstance(element.get("dichroic"), dict)
                else {}
            ),
            "branches": [],
        }

        for branch in element.get("branches") or []:
            if not isinstance(branch, dict):
                continue

            raw_splitter["branches"].append(
                {
                    "id": branch.get("id"),
                    "label": branch.get("label") or branch.get("name"),
                    "mode": branch.get("mode"),
                    "component": (
                        branch.get("component")
                        if isinstance(branch.get("component"), dict)
                        else {}
                    ),
                    "target_ids": _resolve_target_ids(
                        branch.get("target_ids") or [],
                        candidate_terminals or payload["terminals"],
                    ),
                }
            )

        splitter_payload = _splitter_payload(index, raw_splitter, payload["terminals"])
        splitter_payload["id"] = element.get("id") or splitter_payload.get("id")
        splitter_payload["selection_mode"] = element.get("selection_mode") or splitter_payload.get("selection_mode")
        if element.get("default_branch_id"):
            splitter_payload["default_branch_id"] = element.get("default_branch_id")
        splitter_payload["branch_selection_required"] = (
            splitter_payload.get("selection_mode") == "exclusive"
            and len(splitter_payload.get("branches", [])) > 1
        )
        _normalize_splitter_runtime_contract(splitter_payload)

        if routes:
            splitter_payload["routes"] = routes
            splitter_payload["path"] = routes[0]

        if any(
            not branch.get("target_ids")
            for branch in splitter_payload.get("branches", [])
        ):
            payload["metadata"]["graph_incomplete"] = True

        return splitter_payload

    def splitter_payload_from_route_splitter(
        splitter: dict[str, Any],
        index: int,
    ) -> dict[str, Any]:
        routes = _normalize_routes(
            splitter.get("routes")
            or splitter.get("__routes")
            or splitter.get("path")
        )
        candidate_terminals = _candidate_terminals_for_routes(
            payload["terminals"],
            routes,
        )
        raw_splitter: dict[str, Any] = {
            "name": splitter.get("name")
            or splitter.get("display_label")
            or f"Splitter {index + 1}",
            "path": routes[0] if routes else splitter.get("path"),
            "routes": routes,
            "selection_mode": splitter.get("selection_mode"),
            "default_branch_id": splitter.get("default_branch_id"),
            "branches": [],
        }

        for branch in splitter.get("branches") or []:
            if not isinstance(branch, dict):
                continue

            raw_splitter["branches"].append(
                {
                    "id": branch.get("id"),
                    "label": branch.get("label") or branch.get("name"),
                    "mode": branch.get("mode"),
                    "component": (
                        branch.get("component")
                        if isinstance(branch.get("component"), dict)
                        else {}
                    ),
                    "sequence": _json_clone(branch.get("sequence") or []),
                    "target_ids": _resolve_target_ids(
                        branch.get("target_ids") or [],
                        candidate_terminals or payload["terminals"],
                    ),
                    "__routes": list(branch.get("__routes") or []),
                }
            )

        splitter_payload = _splitter_payload(index, raw_splitter, payload["terminals"])
        splitter_payload["id"] = splitter.get("id") or splitter_payload.get("id")
        splitter_payload["selection_mode"] = splitter.get("selection_mode") or splitter_payload.get("selection_mode")
        if splitter.get("default_branch_id"):
            splitter_payload["default_branch_id"] = splitter.get("default_branch_id")
        splitter_payload["branch_selection_required"] = (
            splitter_payload.get("selection_mode") == "exclusive"
            and len(splitter_payload.get("branches", [])) > 1
        )
        # Keep options value consistent with the overridden branch_selection_required.
        if splitter_payload.get("options") and isinstance(
            splitter_payload["options"][0].get("value"), dict
        ):
            splitter_payload["options"][0]["value"]["branch_selection_required"] = (
                splitter_payload["branch_selection_required"]
            )

        for branch_index, branch in enumerate(splitter_payload.get("branches", [])):
            source_branch = (
                (splitter.get("branches") or [])[branch_index]
                if branch_index < len(splitter.get("branches") or [])
                else {}
            )
            if isinstance(source_branch, dict):
                branch["sequence"] = _json_clone(source_branch.get("sequence") or [])
                if source_branch.get("__routes"):
                    branch["__routes"] = list(source_branch.get("__routes") or [])
        _normalize_splitter_runtime_contract(splitter_payload)

        if routes:
            splitter_payload["routes"] = routes
            splitter_payload["path"] = routes[0]

        if any(
            not branch.get("target_ids")
            for branch in splitter_payload.get("branches", [])
        ):
            payload["metadata"]["graph_incomplete"] = True

        return splitter_payload

    stage_indices = {
        "excitation": 0,
        "dichroic": 0,
        "emission": 0,
        "cube": 0,
        "analyzer": 0,
    }

    for element in elements:
        stage_role = element.get("stage_role")

        if stage_role == "splitter":
            continue

        if stage_role not in stage_mappings:
            continue

        index = stage_indices[stage_role]

        if stage_role == "cube":
            stage_mappings[stage_role].append(
                _cube_mechanism_payload(index, element)
            )
        else:
            stage_mappings[stage_role].append(
                _mechanism_payload(prefix_mappings[stage_role], index, element)
            )

        stage_indices[stage_role] += 1

    for splitter_index, splitter in enumerate(derived_route_splitters):
        payload["splitters"].append(
            splitter_payload_from_route_splitter(splitter, splitter_index)
        )

    represented_splitter_ids = {
        splitter.get("id")
        for splitter in derived_route_splitters
        if splitter.get("id")
    }

    unrouted_splitter_ids: list[str] = []
    for element in elements:
        if element.get("stage_role") != "splitter":
            continue
        if element.get("id") in represented_splitter_ids:
            continue
        if not element.get("branches"):
            # A splitter-role element that no light path branches at, and that
            # authors no branches of its own, is an in-line step on its routes.
            # Emitting it as a branchless splitter makes the runtime reject the
            # whole instrument; name it instead so the gap stays visible.
            unrouted_splitter_ids.append(str(element.get("id") or element.get("name") or ""))
            continue

        payload["splitters"].append(
            splitter_payload_from_legacy_element(
                element,
                len(payload["splitters"]),
            )
        )

    if unrouted_splitter_ids:
        payload["metadata"]["unrouted_splitter_ids"] = unrouted_splitter_ids

    payload["stages"] = stage_mappings
    payload["valid_paths"] = calculate_valid_paths(payload)

    # The runtime rebuilds sources, detectors, endpoints and the route catalog
    # from the canonical lists; only these mechanism views are its own.
    runtime_projection = {
        "stages": _json_clone(payload["stages"]),
        "splitters": _json_clone(payload["splitters"]),
        "valid_paths": _json_clone(payload["valid_paths"]),
    }

    canonical_payload = {
        "dto_schema": payload["dto_schema"],
        "metadata": {
            **_json_clone(payload["metadata"]),
            "derived_adapters": ["virtual_microscope"],
        },
        "simulation": {
            "wavelength_grid": _json_clone(payload["metadata"]["wavelength_grid"]),
            "graph_incomplete": payload["metadata"].get("graph_incomplete", False),
            "uses_inferred_terminals": payload["metadata"].get(
                "uses_inferred_terminals",
                False,
            ),
            "default_route": payload["default_route"],
            "route_catalog": _json_clone(payload["available_routes"]),
        },
        "sources": _json_clone(payload["sources"]),
        "optical_path_elements": _json_clone(payload["optical_path_elements"]),
        "endpoints": _json_clone(payload["endpoints"]),
        "hardware_inventory": _json_clone(payload["hardware_inventory"]),
        "hardware_index_map": _json_clone(payload["hardware_index_map"]),
        "route_hardware_usage": _json_clone(payload["route_hardware_usage"]),
        "light_paths": _json_clone(payload["light_paths"]),
        "projections": {
            "virtual_microscope": runtime_projection,
        },
    }

    return _json_clone(canonical_payload)


__all__ = [
    "generate_virtual_microscope_payload",
    "_generate_virtual_microscope_payload_inner",
    "_route_catalog_entries",
]
