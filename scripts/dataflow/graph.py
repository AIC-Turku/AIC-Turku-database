"""Follow every function's readers to the consumer it ends at.

The consumers are what people or CI actually use: the published pages, the
virtual microscope, the Methods generator, the LLM file, the audit PDFs, and the
checks CI or the README runs. Each is reached through an *entry*: a command CI or
the README starts, or a script a page loads. A function whose readers never lead
to an entry is a dead end: nothing that ships uses what it returns.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

SITE = ("Pages", "Virtual microscope", "Methods generator", "LLM file")

# Commands started by CI workflows or documented in the README, and what they feed.
PY_ENTRIES: dict[str, tuple[str, ...]] = {
    "scripts.dashboard_builder": SITE,
    "scripts.generate_audit_pdfs": ("Audit PDFs",),
    "scripts.enrich_sitemap_images": ("Pages",),
    "scripts.submit_indexnow": ("Search-engine ping",),
    "scripts.validate": ("CI: validate",),
    "scripts.code_gates": ("CI: code gates",),
    "scripts.event_problems": ("CI: event problems",),
    "scripts.instrument_fields": ("CI: microscope fields",),
    "scripts.dataflow_map": ("CI: data-flow map",),
    "scripts.generate_templates": ("CI: templates",),
    "scripts.ledger_gaps": ("CI: ledger gaps",),
    "scripts.light_path_model": ("CI: light-path model",),
    "scripts.autofix_yaml": ("CI: YAML autofix",),
    "scripts.planning_eval": ("README: planning eval",),
    "scripts.full_audit": ("README: full audit",),
    # Maintainer tool: writes assets/data/spectra, the dye library the virtual microscope loads.
    "scripts.build_local_spectra_index": ("Virtual microscope",),
}

# Scripts the published pages load, and the consumer each one is part of.
JS_ENTRIES: dict[str, str] = {
    "scripts/templates/virtual_microscope_runtime.js": "Virtual microscope",
    "scripts/templates/virtual_microscope_app.js": "Virtual microscope",
    "assets/javascripts/methods_generator_app.js": "Methods generator",
    "assets/javascripts/dashboard.js": "Pages",
    "assets/javascripts/charts.js": "Pages",
    "assets/javascripts/objective_pool.js": "Pages",
}


@dataclass
class Node:
    """A function, method, class or top-level body in the map.  (Flow DFG-001)"""

    key: str
    path: str
    line: int
    kind: str
    flow_id: str | None
    test: bool
    reads: set[str] = field(default_factory=set)
    weak: set[str] = field(default_factory=set)
    consumers: set[str] = field(default_factory=set)
    readers: set[str] = field(default_factory=set)
    test_readers: set[str] = field(default_factory=set)
    weak_only: bool = False


def roots(nodes: dict[str, Node]) -> dict[str, tuple[str, ...]]:
    """Return the entry scopes and the consumers each one feeds.  (Flow DFG-002)"""
    roots: dict[str, tuple[str, ...]] = {}
    for module, consumers in PY_ENTRIES.items():
        for part in ("<module>", "<main>"):
            if f"{module}:{part}" in nodes:
                roots[f"{module}:{part}"] = consumers
    for path, consumer in JS_ENTRIES.items():
        key = f"{path}:<top>"
        if key in nodes:
            roots[key] = (consumer,)
    for key, node in nodes.items():
        if node.kind == "inline" and not node.test:
            roots[key] = ("Pages",)
    return roots


def _spread(nodes: dict[str, Node], start: str, consumers: tuple[str, ...], weak: bool) -> None:
    """Mark everything ``start`` reads, transitively, as feeding ``consumers``.  (Flow DFG-003)"""
    queue, seen = deque([start]), {start}
    while queue:
        node = nodes[queue.popleft()]
        node.consumers.update(consumers)
        targets = set(node.reads)
        if weak:
            targets |= node.weak
        for key in targets - seen:
            if key in nodes and not nodes[key].test:
                seen.add(key)
                queue.append(key)


def link(nodes: dict[str, Node]) -> None:
    """Fill readers, test readers and consumers on every node.  (Flow DFG-004)"""
    for key, node in nodes.items():
        for read in node.reads | node.weak:
            if read in nodes:
                (nodes[read].test_readers if node.test else nodes[read].readers).add(key)
    entries = roots(nodes)
    for key, consumers in entries.items():
        _spread(nodes, key, consumers, weak=False)
    strong = {key: set(node.consumers) for key, node in nodes.items()}
    for key, consumers in entries.items():
        _spread(nodes, key, consumers, weak=True)
    for key, node in nodes.items():
        node.weak_only = bool(node.consumers) and not strong[key]


def dead_ends(nodes: dict[str, Node]) -> list[Node]:
    """Return the shipped functions no consumer reaches.  (Flow DFG-005)"""
    return sorted(
        (n for n in nodes.values() if not n.test and not n.consumers and n.kind not in {"module"}),
        key=lambda n: (n.path, n.line),
    )
