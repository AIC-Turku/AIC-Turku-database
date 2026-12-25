"""Write a Flow ID into every function that has none.

Python carries it at the end of the docstring's first line, ``(Flow RG-012)``, or
as a one-line docstring when there is none. JavaScript carries it in a comment
line, ``// Flow VMA-012``, right above the definition. Numbers are never reused:
a new function takes the next free number of its file's prefix.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from scripts.dataflow import js_refs

PREFIXES: dict[str, str] = {
    "scripts/audit_packet.py": "AP", "scripts/autofix_yaml.py": "AY", "scripts/build_context.py": "BC",
    "scripts/build_local_spectra_index.py": "SI", "scripts/code_gates.py": "CG",
    "scripts/dashboard/instrument_view.py": "IV", "scripts/dashboard/llm_export.py": "LE",
    "scripts/dashboard/loaders.py": "LD", "scripts/dashboard/methods_export.py": "ME",
    "scripts/dashboard/objective_catalogue.py": "OC", "scripts/dashboard/optical_path_view.py": "OP",
    "scripts/dashboard/qc_metrics.py": "QC", "scripts/dashboard/site_render.py": "SR",
    "scripts/dashboard/vm_export.py": "VE", "scripts/dashboard_builder.py": "DB",
    "scripts/dataflow/graph.py": "DFG", "scripts/dataflow/ids.py": "DFI", "scripts/dataflow/js_refs.py": "DFJ",
    "scripts/dataflow/python_refs.py": "DFP", "scripts/dataflow/report.py": "DFR",
    "scripts/dataflow_map.py": "DFM", "scripts/display_labels.py": "DL",
    "scripts/enrich_sitemap_images.py": "ES", "scripts/full_audit.py": "FA",
    "scripts/event_problems.py": "EVP",
    "scripts/instrument_fields.py": "IFD",
    "scripts/facility_settings.py": "FS",
    "scripts/generate_audit_pdfs.py": "GA", "scripts/generate_templates.py": "GT",
    "scripts/ledger_gaps.py": "LG",
    "scripts/light_path_model.py": "LM", "scripts/lightpath/__init__.py": "LP",
    "scripts/lightpath/legacy_import.py": "LI", "scripts/lightpath/model.py": "LPM",
    "scripts/lightpath/parse_canonical.py": "PC", "scripts/lightpath/route_graph.py": "RG",
    "scripts/lightpath/selected_execution.py": "SE", "scripts/lightpath/spectral_ops.py": "SO",
    "scripts/lightpath/validate_contract.py": "VC", "scripts/lightpath/vm_payload.py": "VP",
    "scripts/objective_pool.py": "OBP",
    "scripts/planning_eval.py": "PE", "scripts/submit_indexnow.py": "SN",
    "scripts/validation/events.py": "VEV", "scripts/validation/instrument.py": "VI",
    "scripts/validation/io.py": "VIO", "scripts/validation/model.py": "VMD",
    "scripts/validation/policy.py": "VPO", "scripts/validation/reporting.py": "VRP",
    "scripts/validation/vocabulary.py": "VOC",
    "scripts/templates/virtual_microscope_runtime.js": "VMR", "scripts/templates/virtual_microscope_app.js": "VMA",
    "assets/javascripts/methods_generator_app.js": "MGA", "assets/javascripts/dashboard.js": "DJS",
    "assets/javascripts/charts.js": "CJS", "assets/javascripts/objective_pool.js": "OPJ",
    "scripts/templates/index.md.j2": "IDX", "scripts/templates/plan_experiments.md.j2": "PLN",
    "scripts/templates/objective_pool.html.j2": "OPT", "scripts/templates/methods_generator.md.j2": "MGT",
    "scripts/templates/virtual_microscope.html.j2": "VMT", "scripts/templates/status.md.j2": "STT",
    "scripts/templates/instrument_spec.md.j2": "IST",
}
_ANY_ID = re.compile(r"\bFlow ([A-Z]{2,4})-(\d{3})\b")


def prefix(path: str) -> str:
    """Return a file's Flow ID prefix; an unknown file is an error.  (Flow DFI-001)"""
    if path not in PREFIXES:
        raise SystemExit(f"{path}: no Flow ID prefix; add one to PREFIXES in scripts/dataflow/ids.py")
    return PREFIXES[path]


def _next_numbers(text: str, code: str):
    """Yield the free numbers of a prefix, above every one in use.  (Flow DFI-002)"""
    used = [int(n) for p, n in _ANY_ID.findall(text) if p == code]
    number = max(used, default=0)
    while True:
        number += 1
        yield f"{code}-{number:03d}"


def _docstring_edit(lines: list[str], node: ast.AST, flow: str) -> None:
    """Append ``(Flow X)`` to the first line of a docstring.  (Flow DFI-003)"""
    doc = node.body[0].value
    first = doc.lineno - 1
    opening = re.match(r"\s*[rRuU]?(\"\"\"|'''|\"|')", lines[first])
    quote = opening.group(1)
    rest = lines[first][opening.end():]
    if doc.end_lineno == doc.lineno:
        cut = lines[first].rstrip().rfind(quote)
        lines[first] = lines[first][:cut].rstrip() + f"  (Flow {flow})" + lines[first][cut:]
        return
    target = first if rest.strip() else next(i for i in range(first + 1, doc.end_lineno) if lines[i].strip())
    lines[target] = lines[target].rstrip() + f"  (Flow {flow})\n"


def assign_python(path: Path, rel: str) -> int:
    """Give every function and class of one Python file a Flow ID.  (Flow DFI-004)"""
    text = path.read_text(encoding="utf-8")
    pending = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not _ANY_ID.search(ast.get_docstring(node, clean=False) or ""):
                pending.append(node)
    if not pending:
        return 0
    pending.sort(key=lambda n: n.lineno)
    numbers = _next_numbers(text, prefix(rel))
    flows = {id(node): next(numbers) for node in pending}
    lines = text.splitlines(keepends=True)
    for node in sorted(pending, key=lambda n: n.lineno, reverse=True):
        if ast.get_docstring(node, clean=False) is not None:
            _docstring_edit(lines, node, flows[id(node)])
            continue
        body = node.body[0]
        if body.lineno == node.lineno:
            raise SystemExit(f"{rel}:{node.lineno} {node.name}: body on the def line; give it its own line")
        indent = " " * body.col_offset
        line = min([body.lineno, *(d.lineno for d in getattr(body, "decorator_list", []))]) - 1
        lines.insert(line, f'{indent}"""(Flow {flows[id(node)]})"""\n')
    path.write_text("".join(lines), encoding="utf-8")
    return len(pending)


def assign_js(path: Path, rel: str) -> int:
    """Give every named function of one script or template a Flow ID.  (Flow DFI-005)"""
    text = path.read_text(encoding="utf-8")
    bodies = [text] if rel.endswith(".js") else [body for _, body, _ in js_refs.inline_scripts(rel, text)]
    lines = text.splitlines(keepends=True)
    inserts = []
    for body in bodies:
        raw = js_refs.tokenize(body)
        comments = {t.line + t.value.count("\n"): t.value for t in raw if t.kind == "comment"}
        tokens = [t for t in raw if t.kind != "comment"]
        for function in js_refs._functions(tokens, comments):
            if function.flow_id is None:
                inserts.append(function.line)
    if not inserts:
        return 0
    inserts.sort()
    numbers = _next_numbers(text, prefix(rel))
    flows = {line: next(numbers) for line in inserts}
    for line in reversed(inserts):
        current = lines[line - 1]
        indent = current[: len(current) - len(current.lstrip())]
        lines.insert(line - 1, f"{indent}// Flow {flows[line]}\n")
    path.write_text("".join(lines), encoding="utf-8")
    return len(inserts)
