"""Functions of the Python sources and the code that reads each one.

A function is *read* by every scope whose code names it: a call, a callback, a
dispatch-table entry or a ``mock.patch("scripts.x.f")`` string. Module-level code
is its own scope (``<module>``), and so is an ``if __name__ == "__main__":`` block
(``<main>``), which runs only when the module is started as a command. A method
reached through an object (``obj.name``) cannot be resolved statically; such a
read is recorded as *weak* against every method of that name.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

FLOW_ID = re.compile(r"\(Flow ([A-Z]{2,4}-\d{3})\)")
_DOTTED = re.compile(r"^scripts(\.[A-Za-z_]\w*)+$")


@dataclass
class Scope:
    """One function, method, class, module body or ``__main__`` block.  (Flow DFP-001)"""

    key: str
    module: str
    path: str
    line: int
    kind: str
    doc: str | None = None
    test: bool = False
    reads: set[str] = field(default_factory=set)
    weak_reads: set[str] = field(default_factory=set)

    @property
    def flow_id(self) -> str | None:
        """Return the Flow ID written in the docstring, if any.  (Flow DFP-002)"""
        found = FLOW_ID.search(self.doc or "")
        return found.group(1) if found else None


@dataclass
class _Module:
    """A parsed module: its definitions and import aliases.  (Flow DFP-003)"""

    name: str
    path: str
    tree: ast.Module
    test: bool
    defs: dict[str, ast.AST] = field(default_factory=dict)
    aliases: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    exports: dict[str, tuple[str, str]] = field(default_factory=dict)


def module_name(path: Path, root: Path) -> str:
    """Return the dotted module name of a source file.  (Flow DFP-004)"""
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _import_target(node: ast.ImportFrom, module: str) -> str:
    """Return the absolute module an ``ImportFrom`` names.  (Flow DFP-005)"""
    if not node.level:
        return node.module or ""
    base = module.split(".")[: -node.level] if node.level else []
    return ".".join([*base, *([node.module] if node.module else [])])


def _collect_aliases(parsed: _Module, package: bool) -> None:
    """Record every import alias of a module, wherever the import sits.  (Flow DFP-006)"""
    anchor = parsed.name + ".__init__" if package else parsed.name
    for node in ast.walk(parsed.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    parsed.aliases[alias.asname] = (alias.name, None)
                else:
                    head = alias.name.split(".")[0]
                    parsed.aliases.setdefault(head, (head, None))
        elif isinstance(node, ast.ImportFrom):
            target = _import_target(node, anchor)
            for alias in node.names:
                parsed.aliases[alias.asname or alias.name] = (target, alias.name)


def _collect_exports(parsed: _Module) -> None:
    """Read a lazy ``_EXPORTS = {name: (module, attr)}`` table.  (Flow DFP-007)"""
    for node in parsed.tree.body:
        if not (isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Dict)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(t, ast.Name) and t.id == "_EXPORTS" for t in targets):
            continue
        for key, value in zip(node.value.keys, node.value.values):
            try:
                name, pair = ast.literal_eval(key), ast.literal_eval(value)
            except ValueError:
                continue
            parsed.exports[name] = tuple(pair)


def parse_modules(root: Path, sources: list[Path], tests: list[Path]) -> dict[str, _Module]:
    """Parse every source and test file into a :class:`_Module`.  (Flow DFP-008)"""
    modules: dict[str, _Module] = {}
    for path, test in [*((p, False) for p in sources), *((p, True) for p in tests)]:
        name = module_name(path, root)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        parsed = _Module(name, path.relative_to(root).as_posix(), tree, test)
        parsed.defs = {
            node.name: node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        _collect_aliases(parsed, path.name == "__init__.py")
        _collect_exports(parsed)
        modules[name] = parsed
    return modules


class _Resolver:
    """Turn names, dotted chains and strings into scope keys.  (Flow DFP-009)"""

    def __init__(self, modules: dict[str, _Module]) -> None:
        """(Flow DFP-031)"""
        self.modules = modules

    def member(self, module: str, attr: str, depth: int = 0) -> str | None:
        """Return the key that ``module.attr`` names, following re-exports.  (Flow DFP-010)"""
        parsed = self.modules.get(module)
        if parsed is None or depth > 8:
            return None
        if attr in parsed.defs:
            return f"{module}:{attr}"
        if f"{module}.{attr}" in self.modules:
            return f"{module}.{attr}:<module>"
        if attr in parsed.aliases:
            return self.alias(parsed, attr, depth + 1)
        if attr in parsed.exports:
            target, name = parsed.exports[attr]
            return self.member(target, name, depth + 1)
        return None

    def alias(self, parsed: _Module, name: str, depth: int = 0) -> str | None:
        """Return the key an imported name stands for.  (Flow DFP-011)"""
        target, attr = parsed.aliases[name]
        if attr is not None and f"{target}.{attr}" in self.modules:
            return f"{target}.{attr}:<module>"
        if attr is None:
            return f"{target}:<module>" if target in self.modules else None
        return self.member(target, attr, depth)

    def chain(self, parsed: _Module, parts: list[str]) -> str | None:
        """Resolve ``a.b.c`` where ``a`` is a module alias or a class.  (Flow DFP-012)"""
        head = parts[0]
        if head in parsed.defs and isinstance(parsed.defs[head], ast.ClassDef) and len(parts) > 1:
            return self._method(parsed.name, head, parts[1])
        if head not in parsed.aliases:
            return None
        key = self.alias(parsed, head)
        for part in parts[1:]:
            if key is None:
                return None
            module, _, name = key.partition(":")
            if name != "<module>":
                node = self._def(key)
                if isinstance(node, ast.ClassDef):
                    return self._method(module, name, part)
                return key
            key = self.member(module, part) or key
            if key.endswith(":<module>") and key.split(":")[0] == module:
                return key
        return key

    def _method(self, module: str, cls: str, name: str) -> str | None:
        """Return ``Class.name`` when the class defines it.  (Flow DFP-013)"""
        node = self.modules[module].defs.get(cls)
        if isinstance(node, ast.ClassDef) and any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == name for item in node.body
        ):
            return f"{module}:{cls}.{name}"
        return f"{module}:{cls}"

    def _def(self, key: str) -> ast.AST | None:
        """Return the top-level definition a key names.  (Flow DFP-014)"""
        module, _, name = key.partition(":")
        parsed = self.modules.get(module)
        return parsed.defs.get(name) if parsed else None

    def dotted(self, text: str) -> str | None:
        """Resolve a ``"scripts.x.y.f"`` string, as ``mock.patch`` takes.  (Flow DFP-015)"""
        parts = text.split(".")
        for cut in range(len(parts) - 1, 0, -1):
            module = ".".join(parts[:cut])
            if module in self.modules:
                rest = parts[cut:]
                key = self.member(module, rest[0])
                if key and len(rest) > 1 and not key.endswith(":<module>"):
                    return self._method(module, rest[0], rest[1])
                return key
        return f"{text}:<module>" if text in self.modules else None


_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _is_main_block(node: ast.stmt) -> bool:
    """Tell whether a statement is ``if __name__ == "__main__":``.  (Flow DFP-016)"""
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    test = node.test
    names = [test.left, *test.comparators]
    return any(isinstance(n, ast.Name) and n.id == "__name__" for n in names) and any(
        isinstance(n, ast.Constant) and n.value == "__main__" for n in names
    )


def _outer_parts(node: ast.AST) -> list[ast.AST]:
    """Return the parts of a definition evaluated in the enclosing scope.  (Flow DFP-017)"""
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    args = node.args
    return [*node.decorator_list, *args.defaults, *(d for d in args.kw_defaults if d is not None)]


def _own_nodes(statements: list[ast.AST]):
    """Yield every node of a scope, not entering nested definitions.  (Flow DFP-018)"""
    stack = list(statements)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, _DEFS):
            stack.extend(_outer_parts(node))
            continue
        stack.extend(ast.iter_child_nodes(node))


def _dotted_parts(node: ast.Attribute) -> list[str] | None:
    """Return ``["a", "b", "c"]`` for ``a.b.c``, or None for other bases.  (Flow DFP-019)"""
    parts = [node.attr]
    while isinstance(node.value, ast.Attribute):
        node = node.value
        parts.append(node.attr)
    if not isinstance(node.value, ast.Name):
        return None
    parts.append(node.value.id)
    return parts[::-1]


def _getattr_name(node: ast.AST) -> str | None:
    """Return ``"name"`` of a ``getattr(obj, "name", ...)`` call.  (Flow DFP-030)"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr"):
        return None
    if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
        return node.args[1].value
    return None


class _Walker:
    """Build the scopes of one module and record what each reads.  (Flow DFP-020)"""

    def __init__(self, parsed: _Module, resolver: _Resolver, scopes: dict[str, Scope]) -> None:
        """(Flow DFP-032)"""
        self.parsed = parsed
        self.resolver = resolver
        self.scopes = scopes

    def run(self) -> None:
        """Walk the module body, its ``__main__`` block and every definition.  (Flow DFP-021)"""
        body = [n for n in self.parsed.tree.body if not _is_main_block(n)]
        mains = [n for n in self.parsed.tree.body if _is_main_block(n)]
        module = self._scope("<module>", 1, "module", ast.get_docstring(self.parsed.tree))
        self._read(module, body, [])
        # Python itself calls a module's __getattr__ and __dir__.
        module.reads.update(f"{self.parsed.name}:{name}" for name in self.parsed.defs if name.startswith("__"))
        if mains:
            main = self._scope("<main>", mains[0].lineno, "main")
            self._read(main, mains, [])
        self._definitions(self.parsed.tree.body, [], None)

    def _scope(self, name: str, line: int, kind: str, doc: str | None = None) -> Scope:
        """Create and register a scope of this module.  (Flow DFP-022)"""
        scope = Scope(f"{self.parsed.name}:{name}", self.parsed.name, self.parsed.path, line, kind, doc,
                      self.parsed.test)
        self.scopes[scope.key] = scope
        return scope

    def _definitions(self, body: list[ast.AST], chain: list[ast.AST], cls: str | None) -> None:
        """Register every function and class under ``chain``.  (Flow DFP-023)"""
        for node in body:
            for inner in _own_nodes([node]) if not isinstance(node, _DEFS) else [node]:
                if not isinstance(inner, _DEFS):
                    continue
                qual = ".".join([*(c.name for c in chain), inner.name])
                kind = "class" if isinstance(inner, ast.ClassDef) else ("method" if cls else "function")
                scope = self._scope(qual, inner.lineno, kind, ast.get_docstring(inner))
                self._read(scope, inner.body, [*chain, inner])
                if isinstance(inner, ast.ClassDef):
                    scope.reads.update(
                        f"{self.parsed.name}:{qual}.{item.name}"
                        for item in inner.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("__")
                    )
                self._definitions(inner.body, [*chain, inner], inner.name if isinstance(inner, ast.ClassDef) else None)

    def _read(self, scope: Scope, statements: list[ast.AST], chain: list[ast.AST]) -> None:
        """Record what the code of one scope names.  (Flow DFP-024)"""
        for node in _own_nodes(statements):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                self._add(scope, self._name(node.id, chain))
            elif isinstance(node, ast.Attribute):
                parts = _dotted_parts(node)
                if parts and parts[0] in {"self", "cls"} and len(parts) == 2:
                    self._add(scope, self._self_method(chain, parts[1]))
                elif parts and len(parts) >= 2:
                    self._add(scope, self.resolver.chain(self.parsed, parts))
                scope.weak_reads.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and _DOTTED.match(node.value):
                self._add(scope, self.resolver.dotted(node.value))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                self._imports(scope, node)
            elif _getattr_name(node):
                scope.weak_reads.add(_getattr_name(node))

    def _imports(self, scope: Scope, node: ast.Import | ast.ImportFrom) -> None:
        """An import reads the imported module's top-level code.  (Flow DFP-025)"""
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        else:
            anchor = self.parsed.name + (".__init__" if self.parsed.path.endswith("__init__.py") else "")
            targets = [_import_target(node, anchor)]
            targets += [f"{targets[0]}.{alias.name}" for alias in node.names]
        for target in targets:
            # Importing ``a.b.c`` also runs the packages ``a`` and ``a.b``.
            parts = target.split(".")
            for depth in range(1, len(parts) + 1):
                if ".".join(parts[:depth]) in self.resolver.modules:
                    self._add(scope, f"{'.'.join(parts[:depth])}:<module>")

    def _name(self, name: str, chain: list[ast.AST]) -> str | None:
        """Resolve a bare name: enclosing functions, module, then imports.  (Flow DFP-026)"""
        for depth in range(len(chain), -1, -1):
            owner = chain[depth - 1] if depth else None
            if isinstance(owner, ast.ClassDef):
                continue
            body = owner.body if owner is not None else self.parsed.tree.body
            for item in _own_nodes(body) if owner is not None else body:
                if isinstance(item, _DEFS) and item.name == name:
                    qual = ".".join([*(c.name for c in chain[:depth]), name])
                    return f"{self.parsed.name}:{qual}"
        if name in self.parsed.aliases:
            return self.resolver.alias(self.parsed, name)
        return None

    def _self_method(self, chain: list[ast.AST], name: str) -> str | None:
        """Resolve ``self.name`` to a method of the enclosing class.  (Flow DFP-027)"""
        for depth in range(len(chain) - 1, -1, -1):
            if isinstance(chain[depth], ast.ClassDef):
                qual = ".".join([*(c.name for c in chain[: depth + 1]), name])
                return f"{self.parsed.name}:{qual}"
        return None

    def _add(self, scope: Scope, key: str | None) -> None:
        """Record a read unless it is the scope reading itself.  (Flow DFP-028)"""
        if key and key != scope.key:
            scope.reads.add(key)


def collect(root: Path, sources: list[Path], tests: list[Path]) -> dict[str, Scope]:
    """Return every Python scope of ``sources`` and ``tests`` with its reads.  (Flow DFP-029)"""
    modules = parse_modules(root, sources, tests)
    resolver = _Resolver(modules)
    scopes: dict[str, Scope] = {}
    for parsed in modules.values():
        _Walker(parsed, resolver, scopes).run()
    for scope in scopes.values():
        scope.reads = {key for key in scope.reads if key in scopes}
    return scopes
