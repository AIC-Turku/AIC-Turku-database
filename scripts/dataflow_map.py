"""Map every function to the code that reads it and the consumer it ends at.

Usage::

    python -m scripts.dataflow_map               # rewrite docs/dataflow_map.*
    python -m scripts.dataflow_map --check       # CI: fail if stale or an ID is missing
    python -m scripts.dataflow_map --assign-ids  # give new functions a Flow ID

The map is ``docs/dataflow_map.md``; ``docs/dataflow_map.dot`` is the function graph
and ``docs/dataflow_map_files.dot`` the file graph (``dot -Tsvg`` renders either).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.dataflow import ids, js_refs, python_refs, report
from scripts.dataflow.graph import JS_ENTRIES, Node, dead_ends, link, roots

REPO = Path(__file__).resolve().parents[1]
OUTPUTS = ("docs/dataflow_map.md", "docs/dataflow_map.dot", "docs/dataflow_map_files.dot")


def _python_files(root: Path) -> list[Path]:
    """Return the Python sources the map covers.  (Flow DFM-001)"""
    return sorted(p for p in (root / "scripts").rglob("*.py") if "__pycache__" not in p.parts)


def _templates(root: Path) -> list[Path]:
    """Return the page templates that hold inline scripts.  (Flow DFM-002)"""
    return sorted((root / "scripts" / "templates").glob("*.j2"))


def build(root: Path = REPO) -> dict[str, Node]:
    """Return every node of the map, linked to its readers and consumers.  (Flow DFM-003)"""
    tests = sorted((root / "tests").glob("*.py"))
    scopes = python_refs.collect(root, _python_files(root), tests)
    scripts = [(path, (root / path).read_text(encoding="utf-8"), "top") for path in JS_ENTRIES]
    for template in _templates(root):
        rel = template.relative_to(root).as_posix()
        scripts += js_refs.inline_scripts(rel, template.read_text(encoding="utf-8"))
    test_texts = [(p.relative_to(root).as_posix(), p.read_text(encoding="utf-8")) for p in tests]
    scopes.update(js_refs.collect(scripts, test_texts))
    methods: dict[str, set[str]] = {}
    for key, scope in scopes.items():
        if scope.kind == "method":
            methods.setdefault(key.rsplit(".", 1)[-1], set()).add(key)
    nodes = {
        key: Node(key, s.path, s.line, s.kind, s.flow_id, s.test, set(s.reads),
                  {m for name in s.weak_reads for m in methods.get(name, ())})
        for key, s in scopes.items()
    }
    link(nodes)
    return nodes


def render(nodes: dict[str, Node]) -> dict[str, str]:
    """Return the text of every output file.  (Flow DFM-004)"""
    entries = roots(nodes)
    return dict(zip(OUTPUTS, (
        report.markdown(nodes, entries, dead_ends(nodes)),
        report.dot_functions(nodes, entries),
        report.dot_modules(nodes, entries),
    )))


def id_problems(nodes: dict[str, Node]) -> list[str]:
    """Return functions without a Flow ID and IDs used twice.  (Flow DFM-005)"""
    problems, seen = [], {}
    for node in sorted(nodes.values(), key=lambda n: (n.path, n.line)):
        if node.test or node.kind in {"module", "main", "top", "inline"}:
            continue
        name = node.key.rsplit(":", 1)[1]
        if not node.flow_id:
            problems.append(f"{node.path}:{node.line} {name}: no Flow ID (run --assign-ids)")
        elif node.flow_id in seen:
            problems.append(f"{node.path}:{node.line} {name}: Flow ID {node.flow_id} also on {seen[node.flow_id]}")
        else:
            seen[node.flow_id] = name
    return problems


def assign_ids(root: Path = REPO) -> int:
    """Write a Flow ID into every function that has none.  (Flow DFM-006)"""
    count = sum(ids.assign_python(p, p.relative_to(root).as_posix()) for p in _python_files(root))
    count += sum(ids.assign_js(root / path, path) for path in JS_ENTRIES)
    for template in _templates(root):
        rel = template.relative_to(root).as_posix()
        if js_refs.inline_scripts(rel, template.read_text(encoding="utf-8")):
            count += ids.assign_js(template, rel)
    return count


def main(argv: list[str] | None = None) -> int:
    """Rewrite or check the map.  (Flow DFM-007)"""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if the map is stale or an ID is missing")
    parser.add_argument("--assign-ids", action="store_true", help="give every function without one a Flow ID")
    args = parser.parse_args(argv)
    if args.assign_ids:
        print(f"Flow IDs written: {assign_ids()}")
    nodes = build()
    problems = id_problems(nodes)
    outputs = render(nodes)
    if args.check:
        problems += [f"{path} is out of date: run python -m scripts.dataflow_map"
                     for path, text in outputs.items()
                     if not (REPO / path).exists() or (REPO / path).read_text(encoding="utf-8") != text]
    else:
        for path, text in outputs.items():
            (REPO / path).write_text(text, encoding="utf-8")
    for problem in problems:
        print(problem)
    print(f"data-flow map: {len(dead_ends(nodes))} dead end(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
