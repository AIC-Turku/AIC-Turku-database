"""Virtual-microscope page payload.

The page embeds, for each active instrument, the canonical light-path DTO that
build_context keeps as ``context.vm_payload``. The DTO also feeds the LLM export,
whose route topology needs each route's graph; the browser never reads it, so
those route keys are left out of the page rather than shipped twice.

display_name is UI metadata only; it must not be treated as route truth.
"""

from __future__ import annotations

import copy
from typing import Any

# Route keys the virtual-microscope scripts never read.
_UNREAD_ROUTE_KEYS = ("graph_nodes", "graph_edges", "route_identity", "route_warnings", "illumination_mode")


def vm_page_payload(vm_payload: dict[str, Any], display_name: Any) -> dict[str, Any]:
    """Return a copy of an instrument's VM payload as the page embeds it."""
    payload = copy.deepcopy(vm_payload)
    payload["display_name"] = display_name
    for route in payload.get("light_paths") or []:
        if isinstance(route, dict):
            for key in _UNREAD_ROUTE_KEYS:
                route.pop(key, None)
    return payload


__all__ = ["vm_page_payload"]
