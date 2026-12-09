"""Virtual-microscope page payload.

The page embeds, for each active instrument, the canonical light-path DTO that
build_context keeps as ``context.vm_payload``. The DTO also feeds the LLM export,
whose route topology needs each route's graph; the browser never reads it, so
those route keys, and the instrument-level hardware inventory and index map,
are left out of the page rather than shipped unread; the page's copy of the
metadata contract stops naming them too.

display_name is UI metadata only; it must not be treated as route truth.
"""

from __future__ import annotations

import copy
from typing import Any

# Instrument and route keys the virtual-microscope scripts never read.
_UNREAD_KEYS = ("hardware_inventory", "hardware_index_map")
_UNREAD_ROUTE_KEYS = ("graph_nodes", "graph_edges", "route_identity", "route_warnings", "illumination_mode")


def vm_page_payload(vm_payload: dict[str, Any], display_name: Any) -> dict[str, Any]:
    """Return a copy of an instrument's VM payload as the page embeds it.  (Flow VE-001)"""
    payload = copy.deepcopy(vm_payload)
    payload["display_name"] = display_name
    for key in _UNREAD_KEYS:
        payload.pop(key, None)
    _drop_unread_contract_keys(payload.get("metadata"))
    for route in payload.get("light_paths") or []:
        if isinstance(route, dict):
            for key in _UNREAD_ROUTE_KEYS:
                route.pop(key, None)
    return payload


def _drop_unread_contract_keys(metadata: Any) -> None:
    """Stop the page's metadata contract naming the keys the page omits.  (Flow VE-002)"""
    if not isinstance(metadata, dict):
        return
    if metadata.get("hardware_contract") in _UNREAD_KEYS:
        metadata.pop("hardware_contract")
    rendering = metadata.get("primary_rendering_contract")
    if isinstance(rendering, dict):
        for key in _UNREAD_KEYS:
            rendering.pop(key, None)


__all__ = ["vm_page_payload"]
