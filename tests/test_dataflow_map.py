"""The data-flow map: tokenizer, reader resolution, dead ends and Flow IDs."""

from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

from scripts.dataflow import graph, ids, js_refs, python_refs
from scripts.dataflow.graph import Node, dead_ends, link


def _nodes(scopes) -> dict[str, Node]:
    return {k: Node(k, s.path, s.line, s.kind, s.flow_id, s.test, set(s.reads)) for k, s in scopes.items()}


class TokenizerTests(unittest.TestCase):
    def test_template_expressions_and_regex_literals_are_tokenized(self) -> None:
        tokens = js_refs.tokenize("const a = `x ${helper(1)} y`; const r = /a{2}/g; go(r);")
        names = [t.value for t in tokens if t.kind == "id"]
        self.assertIn("helper", names)
        self.assertIn("go", names)
        self.assertEqual([t.kind for t in tokens if t.value.startswith("/a")], ["regex"])


class ReadsTests(unittest.TestCase):
    def test_js_reads_follow_scopes_exports_and_publication(self) -> None:
        runtime = (
            "x.js", "(function(){ function used(){} function unused(){} return { used, unused }; })();", "top")
        app = ("y.js", "(function(){ const r = window.R; function main(){ return r.used(); } main();\n"
                       "window.api = function api(){ return 1; }; })();", "top")
        old_entries = dict(graph.JS_ENTRIES)
        graph.JS_ENTRIES.clear()
        graph.JS_ENTRIES.update({"x_runtime.js": "VM", "y.js": "VM"})
        try:
            scopes = js_refs.collect([("x_runtime.js", runtime[1], "top"), app], [])
            nodes = _nodes(scopes)
            link(nodes)
        finally:
            graph.JS_ENTRIES.clear()
            graph.JS_ENTRIES.update(old_entries)
        dead = {n.key.split(":")[1] for n in dead_ends(nodes)}
        self.assertEqual(dead, {"unused", "api"})

    def test_python_dead_end_is_found_and_test_reads_do_not_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "__init__.py").write_text("")
            (root / "scripts" / "dashboard_builder.py").write_text(
                "from scripts.helpers import used\n\n\ndef main():\n    return used()\n\n\n"
                "if __name__ == '__main__':\n    main()\n")
            (root / "scripts" / "helpers.py").write_text(
                "def used():\n    return 1\n\n\ndef tested_only():\n    return 2\n")
            (root / "tests").mkdir()
            (root / "tests" / "test_x.py").write_text("from scripts.helpers import tested_only\ntested_only()\n")
            sources = sorted((root / "scripts").glob("*.py"))
            scopes = python_refs.collect(root, sources, [root / "tests" / "test_x.py"])
        nodes = _nodes(scopes)
        link(nodes)
        dead = [n.key for n in dead_ends(nodes)]
        self.assertEqual(dead, ["scripts.helpers:tested_only"])
        self.assertTrue(nodes["scripts.helpers:tested_only"].test_readers)


class FlowIdTests(unittest.TestCase):
    def test_ids_are_added_once_to_docstrings_and_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            py = Path(tmp) / "m.py"
            py.write_text('def a():\n    """Do a."""\n    return 1\n\n\ndef b():\n    return 2\n')
            js = Path(tmp) / "m.js"
            js.write_text("function f() {\n  return 1;\n}\n")
            old = dict(ids.PREFIXES)
            ids.PREFIXES.update({"m.py": "MM", "m.js": "MJ"})
            try:
                self.assertEqual(ids.assign_python(py, "m.py"), 2)
                self.assertEqual(ids.assign_python(py, "m.py"), 0)
                self.assertEqual(ids.assign_js(js, "m.js"), 1)
                self.assertEqual(ids.assign_js(js, "m.js"), 0)
            finally:
                ids.PREFIXES.clear()
                ids.PREFIXES.update(old)
            tree = ast.parse(py.read_text())
            docs = [ast.get_docstring(node) for node in tree.body]
            self.assertEqual(docs, ["Do a.  (Flow MM-001)", "(Flow MM-002)"])
            self.assertTrue(js.read_text().startswith("// Flow MJ-001\nfunction f()"))


if __name__ == "__main__":
    unittest.main()
