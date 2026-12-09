"""The source scanners of the MorphoBricks-Spec ADR 0014 gates G4, G5, G6, G8 and G9.

Shared by every brick (ADR 0014 S9): this file is vendored byte for byte into each brick's
``tools/gates/`` by the Spec's ``tools/vendor_gates.py``. Never edit a brick's copy; fix the Spec.

Each scanner reads Python source (a package module, or a notebook's code cell) and returns
:class:`Finding` objects. A finding names its file, its function and what it is, without line
numbers, so that its baseline key stays stable while unrelated code moves; ``size`` says how large
it is (a count, a number of statements, tokens or lines). ``gates.py`` compares the findings with
the brick's shrink-only baseline (G2).

- G4 :func:`primitive_calls`: the numerical primitives that implement statistics, called only from
  the home modules the register names for them.
- G5 :func:`body_clones` and :func:`token_clones`: function bodies equal after normalising
  identifiers and literals (or with a token similarity of at least 0.85), and text clones of at
  least 50 tokens over the code and the notebooks.
- G6 :func:`constant_uses`: a registered constant assigned twice, or its value written as a literal
  (a default, a comparison or a keyword argument) in a module that does not import it.
- G8 :func:`layer_imports`: core importing orchestration or wrappers, orchestration importing
  wrappers, wrappers importing a core module or a private name.
- G9 :func:`thin_cell` and :func:`thin_command`: notebook cells and CLI commands that hold logic.

Standard library only, Python 3.11 or newer.
"""

from __future__ import annotations

import ast
import difflib
import io
import itertools
import math
import re
import sys
import tokenize
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

STATISTICS_PRIMITIVES = ("false_discovery_control",)
"""G4 primitives matched by their own name (``scipy.stats`` calls and ``ttest_*`` are matched apart)."""
DRAWS = {"permutation": "permutation draw", "permuted": "permutation draw", "shuffle": "permutation draw",
         "choice": "resampling draw", "integers": "resampling draw", "randint": "resampling draw"}
"""Generator methods that draw permutations or resampling indices (G4)."""
ANY_PRIMITIVE = "*"
"""In the register's ``[primitives.homes]``: the module is a home of every primitive."""
NUMERICAL_MODULES = ("numpy", "pandas", "scipy", "torch")
"""G9: a call into these modules from a wrapper is a computation, unless listed as a display call."""
GEOMETRY_KEYWORDS = frozenset(
    {"width", "height", "figsize", "dpi", "fontsize", "linewidth", "maxsize", "layout", "s", "markersize",
     "zorder", "pad", "rotation", "step"}
)
"""G6: keyword arguments of plot and widget geometry, which ADR 0014 G6 does not scan. ``alpha``, ``size``,
``value``, ``min`` and ``max`` are scanned: they carry an alpha, a permutation count or a threshold as often
as an opacity or a slider's range. ``step`` is not (Spec issue 105): it is the spacing of the values a
widget offers, and matched every ``step=0.5`` slider against a registered 0.5 threshold."""
LOGARITHMS = frozenset({"log", "log2", "log10", "log1p"})


@dataclass(frozen=True)
class Limits:
    """The thresholds of G5 and G9. The defaults are ADR 0014's minimums; a brick may only tighten them."""

    min_body_statements: int = 6
    """G5: bodies shorter than this are not compared (lower is stricter)."""
    similarity: float = 0.85
    """G5: token similarity from which two bodies count as one (lower is stricter)."""
    min_clone_tokens: int = 50
    """G5: the shortest text clone reported (lower is stricter)."""
    max_cell_lines: int = 15
    """G9: the longest notebook cell, in code lines (lower is stricter)."""
    max_command_statements: int = 25
    """G9: the longest CLI command body, in statements (lower is stricter)."""

    def weaker_than_adr(self) -> list[str]:
        """Return each threshold set weaker than ADR 0014's minimum (G1: the gate then fails)."""
        adr, problems = Limits(), []
        for name in adr.__dataclass_fields__:
            value, minimum = getattr(self, name), getattr(adr, name)
            kinds = int if isinstance(minimum, int) else (int, float)
            if isinstance(value, bool) or not isinstance(value, kinds):
                problems.append(f"{name} = {value!r} is not a {type(minimum).__name__}")
            elif not math.isfinite(value) or value <= 0:
                problems.append(f"{name} = {value!r} is not a finite positive number")
            elif value > minimum:
                problems.append(f"{name} = {value} is weaker than ADR 0014's {minimum}")
        return problems


@dataclass(frozen=True)
class Finding:
    """One gate finding: its ``gate``, ``file``, ``function`` and ``what``, a ``size`` and a ``detail``."""

    gate: str
    file: str
    function: str
    what: str
    size: int
    detail: str

    @property
    def key(self) -> str:
        """Return the key the baseline records this finding under (no line numbers)."""
        return f"{self.gate} {self.file}::{self.function} {self.what}"


@dataclass
class Unit:
    """One piece of parsed source: a package module (``module`` set) or a notebook cell.

    ``is_package`` marks an ``__init__.py``, whose relative imports resolve from itself.
    """

    name: str
    text: str
    module: str | None = None
    is_package: bool = False
    tree: ast.Module = field(init=False)

    def __post_init__(self) -> None:
        self.tree = ast.parse(self.text, filename=self.name)


def _finding(gate: str, location: str, what: str, size: int, detail: str) -> Finding:
    """Return a finding at ``location``: ``file::function``, or a notebook cell ``notebook#cell title``."""
    if "::" not in location and "#" in location:
        file, _, function = location.partition("#")
        return Finding(gate, file, f"#{function}", what, size, detail)
    file, _, function = location.partition("::")
    return Finding(gate, file, function or "<module>", what, size, detail)


def import_aliases(unit: Unit) -> dict[str, str]:
    """Return each local name bound by an import, mapped to the dotted name it stands for."""
    aliases: dict[str, str] = {}
    for node in ast.walk(unit.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                aliases[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom):
            base = resolve_from(node, unit)
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{base}.{alias.name}" if base else alias.name
    return aliases


def resolve_from(node: ast.ImportFrom, unit: Unit) -> str:
    """Return the absolute module an ``ImportFrom`` reads from (relative imports resolved)."""
    if not node.level:
        return node.module or ""
    parts = (unit.module or "").split(".")
    package = parts if unit.is_package else parts[:-1]
    base = package[: len(package) - (node.level - 1)]
    return ".".join([*base, node.module] if node.module else base)


def dotted(node: ast.AST, aliases: Mapping[str, str]) -> str:
    """Return the dotted name of a call target, its first part resolved through the imports."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return "." + ".".join(reversed(parts)) if parts else ""
    head = aliases.get(node.id, node.id)
    return ".".join([head, *reversed(parts)])


def function_spans(tree: ast.AST) -> list[tuple[int, int, str]]:
    """Return ``(first line, last line, qualified name)`` of every function and class, outer first."""
    spans: list[tuple[int, int, str]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}"
                spans.append((child.lineno, child.end_lineno or child.lineno, name))
                visit(child, name + ".")
            else:
                visit(child, prefix)

    visit(tree, "")
    return spans


def where(spans: Sequence[tuple[int, int, str]], line: int) -> str:
    """Return the innermost function or class holding ``line`` (``<module>`` outside every one)."""
    found = "<module>"
    for start, end, name in spans:
        if start <= line <= end:
            found = name
    return found


def _location(unit: Unit, spans: Sequence[tuple[int, int, str]], line: int) -> str:
    """Return ``file::function`` for a module line, or the cell's name for a notebook cell."""
    return f"{unit.name}::{where(spans, line)}" if unit.module else unit.name


# --- G4: statistics primitives -----------------------------------------------------------


GENERATOR_FACTORIES = ("numpy.random.default_rng", "numpy.random.Generator", "numpy.random.RandomState",
                      "random.Random")
"""Calls that make a random generator: a name bound to one is a generator, whatever it is called (audit F10)."""


def generator_names(tree: ast.AST, aliases: Mapping[str, str]) -> set[str]:
    """Return the names bound to a new random generator (``g = np.random.default_rng(0)``)."""
    return {name for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
            and dotted(node.value.func, aliases) in GENERATOR_FACTORIES
            for target in node.targets for name in _target_names(target)}


def primitive(call: ast.Call, aliases: Mapping[str, str], extra: Iterable[str],
              generators: frozenset[str] = frozenset()) -> str | None:
    """Return the G4 primitive ``call`` is (ADR 0014's default list, plus ``extra``), or None."""
    name = dotted(call.func, aliases)
    last = name.rsplit(".", 1)[-1]
    keywords = {keyword.arg for keyword in call.keywords}
    if name.startswith("scipy.stats.") or last.startswith("ttest_") or last in STATISTICS_PRIMITIVES:
        return f"scipy.stats.{last}" if name.startswith("scipy.stats.") else last
    if last in {"var", "std", "nanvar", "nanstd"} and ("ddof" in keywords or (
            name.startswith("numpy.") and len(call.args) >= 5)):  # numpy's 5th positional is ddof (audit F09)
        return f"{last} with ddof"
    if last in {"median", "nanmedian"} and call.args and isinstance(call.args[0], ast.Call):
        if dotted(call.args[0].func, aliases).rsplit(".", 1)[-1] in {"abs", "absolute"}:
            return "median of absolute deviations"
    if last in LOGARITHMS and call.args and _ratio_of_means(call.args[0], aliases):
        return "log of a ratio of means"
    if last in DRAWS and (name.startswith("numpy.random.") or (
            isinstance(call.func, ast.Attribute) and (_is_generator(call.func.value, aliases) or (
                isinstance(call.func.value, ast.Name) and call.func.value.id in generators)))):
        return DRAWS[last]
    if last == "argsort" and any(_random_keys(node, aliases) for node in ast.walk(call)):
        return "permutation keys"
    return last if last in set(extra) or name in set(extra) else None


def _ratio_of_means(node: ast.AST, aliases: Mapping[str, str]) -> bool:
    """Return whether ``node`` divides one mean by another."""
    if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)):
        return False
    return all(
        any(isinstance(n, ast.Call) and dotted(n.func, aliases).endswith("mean") for n in ast.walk(side))
        for side in (node.left, node.right)
    )


GENERATOR = re.compile(r"rng|random|generator|(^|[._])gen($|[._\d])")
"""What a random generator's name looks like (``rng``, ``gen``, ``np.random``, ``self._generator``)."""


def _is_generator(node: ast.AST, aliases: Mapping[str, str]) -> bool:
    """Return whether ``node`` names a random generator, read through the imports (``npr`` -> numpy.random)."""
    text = (dotted(node, aliases) if isinstance(node, (ast.Name, ast.Attribute)) else ast.unparse(node)).lower()
    return bool(GENERATOR.search(text))


def _random_keys(node: ast.AST, aliases: Mapping[str, str]) -> bool:
    """Return whether ``node`` draws uniform random keys (``rng.random(...)``)."""
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "random"
            and _is_generator(node.func.value, aliases))


def primitive_calls(unit: Unit, extra: Iterable[str], homes: Mapping[str, Sequence[str]]) -> list[Finding]:
    """G4: return the calls of statistics primitives outside the home modules named for them."""
    aliases, spans = import_aliases(unit), function_spans(unit.tree)
    allowed = set(homes.get(unit.module or "", ()))
    if ANY_PRIMITIVE in allowed:
        return []
    counts: Counter[tuple[str, str]] = Counter()
    lines: defaultdict[tuple[str, str], list[int]] = defaultdict(list)
    generators = frozenset(generator_names(unit.tree, aliases))
    for node in ast.walk(unit.tree):
        found = None
        if isinstance(node, ast.Call):
            found = primitive(node, aliases, extra, generators)
        elif isinstance(node, ast.ImportFrom) and resolve_from(node, unit) == "scipy.stats" and any(
                alias.name == "*" for alias in node.names):
            found = "scipy.stats.* (a star import hides which primitives are called)"
        if found and found not in allowed:
            key = (_location(unit, spans, node.lineno), found)
            counts[key] += 1
            lines[key].append(node.lineno)
    return [_finding("G4", location, f"calls {found}", count,
                     f"{unit.name}:{lines[(location, found)]} calls {found} outside its home module")
            for (location, found), count in sorted(counts.items())]


# --- G5: duplicates ----------------------------------------------------------------------


def _shape(node: ast.AST) -> Iterator[str]:
    """Yield the node kinds of ``node`` in source order (depth first), identifiers and literals left out.

    Two bodies with the same shape differ only in names and literals (G5's normalisation). An
    operator is kept with its node (``BinOpAdd``), and a block's end is marked, so that the
    sequence keeps the nesting.
    """
    op = getattr(node, "op", None)
    yield type(node).__name__ + (type(op).__name__ if op is not None else "")
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.expr_context, ast.operator, ast.unaryop, ast.boolop)):
            continue
        yield from _shape(child)
    if isinstance(node, ast.stmt) and any(isinstance(getattr(node, f, None), list) and getattr(node, f)
                                          and isinstance(getattr(node, f)[0], ast.stmt)
                                          for f in ("body", "orelse", "finalbody")):
        yield "end"


def _body(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    """Return a function's statements after its docstring."""
    first = function.body[0]
    docstring = (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                 and isinstance(first.value.value, str))
    return function.body[1:] if docstring and len(function.body) > 1 else function.body


def _normalised_bodies(units: Iterable[Unit], limits: Limits) -> Iterator[tuple[str, int, list[str]]]:
    """Yield ``(location, statements, tokens)`` of every function body of at least the minimum size."""
    for unit in units:
        spans = function_spans(unit.tree)
        for node in ast.walk(unit.tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = _body(node)
            statements = sum(isinstance(n, ast.stmt) for stmt in body for n in ast.walk(stmt))
            if statements < limits.min_body_statements:
                continue
            tokens = [kind for stmt in body for kind in _shape(stmt)]
            location = f"{unit.name}::{where(spans, node.lineno)}" if unit.module else unit.name
            yield location, statements, tokens


def body_clones(units: Iterable[Unit], limits: Limits = Limits()) -> list[Finding]:
    """G5: return pairs of bodies equal after normalisation, or with a token similarity of 0.85 or more.

    Bodies are compared shortest first, so that the search stops as soon as the length ratio alone
    rules a pair out (a pair whose lengths differ by more than the similarity cannot reach it).
    """
    bodies = sorted(_normalised_bodies(units, limits), key=lambda body: len(body[2]))
    findings = []
    matcher = difflib.SequenceMatcher(autojunk=False)
    for index, (second, n_second, b) in enumerate(bodies):
        matcher.set_seq2(b)  # indexed once, compared with every shorter body in reach
        for first, n_first, a in reversed(bodies[:index]):
            if len(a) < limits.similarity * len(b):
                break
            if a == b:
                ratio = 1.0
            else:
                matcher.set_seq1(a)
                if matcher.real_quick_ratio() < limits.similarity or matcher.quick_ratio() < limits.similarity:
                    continue
                ratio = matcher.ratio()
            if ratio >= limits.similarity:
                here, there = sorted((first, second))
                findings.append(_finding("G5", here, f"body ~ {there}", min(n_first, n_second),
                                         f"{here} ~ {there}: similarity {ratio:.2f}"))
    return findings


def code_tokens(text: str) -> list[tuple[str, int]]:
    """Return ``(token, line)`` of the code's tokens without comments, layout and docstrings."""
    skipped = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
               tokenize.ENCODING, tokenize.ENDMARKER}
    tokens: list[tuple[str, int]] = []
    statement_start = True
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type in {tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}:
            statement_start = True
        if token.type in skipped:
            continue
        if token.type == tokenize.STRING and statement_start:  # a docstring or a bare string statement
            statement_start = False
            continue
        statement_start = False
        tokens.append((token.string, token.start[0]))
    return tokens


def _line_locations(unit: Unit) -> list[str]:
    """Return, for each line of the unit, the location a clone there is reported under."""
    spans = function_spans(unit.tree)
    n_lines = unit.text.count("\n") + 2
    return [_location(unit, spans, line) for line in range(n_lines)]


def token_clones(units: Sequence[Unit], limits: Limits = Limits()) -> list[Finding]:
    """G5: return the text clones of at least 50 tokens between two places (functions or cells).

    A window of tokens is indexed by its hash, so memory stays linear in the size of the code.
    """
    width = limits.min_clone_tokens
    streams = [(code_tokens(unit.text), _line_locations(unit)) for unit in units]
    windows: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    for index, (tokens, _) in enumerate(streams):
        words = [token for token, _ in tokens]
        for start in range(len(words) - width + 1):
            windows[hash(tuple(words[start: start + width]))].append((index, start))
    covered: defaultdict[tuple[str, str], set[tuple[int, int]]] = defaultdict(set)
    for places in windows.values():
        if len(places) < 2:
            continue
        same: defaultdict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
        for unit_index, start in places:  # equal hashes are compared token by token (audit F12)
            same[tuple(token for token, _ in streams[unit_index][0][start: start + width])].append((unit_index, start))
        for group in same.values():
            by_location: defaultdict[str, list[tuple[int, int]]] = defaultdict(list)
            for unit_index, start in group:  # a window repeated inside one place is not a clone of it
                by_location[streams[unit_index][1][streams[unit_index][0][start][1]]].append((unit_index, start))
            for first, second in itertools.combinations(sorted(by_location), 2):
                covered[(first, second)].update((unit_index, start + k) for unit_index, start in by_location[first]
                                                for k in range(width))
    return [_finding("G5", first, f"clone ~ {second}", len(tokens),
                     f"{first} ~ {second}: {len(tokens)} tokens repeated")
            for (first, second), tokens in sorted(covered.items())]


# --- G6: constants -----------------------------------------------------------------------


def literal_value(node: ast.AST | None) -> float | None:
    """Return a numeric literal's value as a float (a negated one included; booleans are not numbers), else None.

    G3 and G6 compare with :func:`literal_number`, which keeps the literal's type; this float form is kept
    for callers that only need the number.
    """
    number = literal_number(node)
    return None if number is None else float(number)


def literal_number(node: ast.AST | None) -> int | float | None:
    """Return a numeric literal as written: an ``int`` or a ``float`` (a negated one included), else None.

    Booleans and complex numbers are not numbers here.
    """
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = literal_number(node.operand)
        return None if value is None else -value
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def registered_number(value: object) -> int | float:
    """Return a register's ``value`` as the number it states: a TOML integer stays an ``int``, a TOML float a
    ``float`` (``2`` and ``2.0`` are different constants, Spec issue 105); a string is read as a float."""
    if type(value) in (int, float):
        return value  # type: ignore[return-value]
    return float(value)  # type: ignore[arg-type]


def same_number(literal: int | float | None, value: int | float) -> bool:
    """G6: whether a literal restates a registered value: the same type and the same value.

    An ``int`` literal never matches a ``float`` constant, nor the reverse: ``len(groups) < 2`` is not a
    copy of ``HIGH = 2.0`` (Spec issue 105).
    """
    return literal is not None and type(literal) is type(value) and literal == value


def _checked_literals(tree: ast.AST) -> Iterator[ast.AST]:
    """Yield the literals G6 checks: function defaults, comparison operands and keyword arguments.

    Keyword arguments of plot and widget geometry (:data:`GEOMETRY_KEYWORDS`) are not scanned.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.arguments):
            yield from node.defaults
            yield from (default for default in node.kw_defaults if default is not None)
        elif isinstance(node, ast.Compare):
            yield node.left
            yield from node.comparators
        elif isinstance(node, ast.keyword) and node.arg not in GEOMETRY_KEYWORDS:
            yield node.value


def _target_names(target: ast.AST) -> set[str]:
    """Return the names a target binds: a name, or the names inside a tuple, list or starred target.

    ``table.ALPHA = 1`` and ``table[ALPHA] = 1`` bind no name (audit F17): the receiver and the index
    are read, not bound.
    """
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(_target_names(element) for element in target.elts))
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return set()


def _bound_names(node: ast.AST) -> set[str]:
    """Return the names a statement or expression binds (assignments, unpacking, walrus, loop targets)."""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr, ast.For, ast.AsyncFor, ast.comprehension)):
        targets = [node.target]
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        targets = [item.optional_vars for item in node.items if item.optional_vars is not None]
    else:
        return set()
    return {name for target in targets for name in _target_names(target)}


def _imported_names(unit: Unit, aliases: Mapping[str, str]) -> set[str]:
    """Return the dotted names the unit imports or reads through an imported module.

    ``from home import ALPHA as A`` and ``from pkg import home`` then ``home.ALPHA`` both import
    ``home.ALPHA`` (audit F15). A constant is imported by its name, never by its value (audit F16).
    """
    names = set(aliases.values())
    names |= {dotted(node, aliases) for node in ast.walk(unit.tree) if isinstance(node, ast.Attribute)}
    return names


def constant_uses(unit: Unit, constants: Sequence[Mapping[str, object]]) -> list[Finding]:
    """G6: return second assignments of registered constants, and their values written as literals.

    A constant with ``scan_value = false`` (a value too common to tell apart, with the owner's
    recorded ``why``) is still refused when assigned twice; only its literal scan is off.
    """
    aliases, spans = import_aliases(unit), function_spans(unit.tree)
    findings: Counter[tuple[str, str]] = Counter()
    imported = _imported_names(unit, aliases)
    for constant in constants:
        name, home, value = str(constant["name"]), str(constant["home"]), registered_number(constant["value"])
        bindings = sorted((node.target.lineno if isinstance(node, ast.comprehension) else node.lineno)
                          for node in ast.walk(unit.tree) if name in _bound_names(node))
        if unit.module == home:
            bindings = bindings[1:]  # its one assignment; any other is a second one (audit F14)
        for line in bindings:
            findings[(_location(unit, spans, line), f"assigns {name}")] += 1
        if unit.module == home or f"{home}.{name}" in imported or not constant.get("scan_value", True):
            continue
        for node in _checked_literals(unit.tree):
            if same_number(literal_number(node), value):
                findings[(_location(unit, spans, node.lineno), f"literal {name}")] += 1
    return [_finding("G6", location, what, count,
                     f"{location} {what} ({count}x) instead of importing it from its home module")
            for (location, what), count in sorted(findings.items())]


# --- G8: layers --------------------------------------------------------------------------

ORDER = {"pure": 0, "io": 0, "orchestration": 1, "ui": 1, "api": 2, "wrapper": 3}
"""Layers from the core outwards (G8): the core imports only the core, nothing imports a wrapper,
and a wrapper imports only the public API (the root and orchestration, never a core module or a
private name). Orchestration may import the package root (its version, its public names).

``pure`` and ``io`` are the core; ``orchestration`` and ``ui`` (the ``code_rules.py`` layers)
are orchestration; ``api`` is the package root that re-exports the public API; ``wrapper`` is a
module the register names as a wrapper (or a module of a layer it names as wrappers). G8 is
ADR 0014's rule only: what a layer may do inside itself (a pure module doing no I/O, a UI module
not computing) is ``code_rules.py``'s.
"""
CORE = frozenset({"pure", "io"})


def imported_modules(unit: Unit, package: str) -> Iterator[tuple[str, str, int]]:
    """Yield ``(module, name, line)`` for every name the unit imports from ``package``.

    Lazy imports inside functions count, and so does ``importlib.import_module("pkg.x")`` with a
    literal name, under any alias (audit F22); a function of another module that is also named
    ``import_module`` is not an import (audit F23).
    """
    aliases = import_aliases(unit)
    for node in ast.walk(unit.tree):
        if (isinstance(node, ast.Call) and dotted(node.func, aliases) == "importlib.import_module"
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            name = node.args[0].value
            if name == package or name.startswith(package + "."):
                yield name, "", node.lineno
        if isinstance(node, ast.ImportFrom):
            base = resolve_from(node, unit)
            if base == package or base.startswith(package + "."):
                for alias in node.names:
                    yield base, alias.name, node.lineno
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == package or alias.name.startswith(package + "."):
                    yield alias.name, "", node.lineno


def _private(module: str, name: str) -> bool:
    """Return whether ``module.name`` is private (any part starts with ``_``, dunders excepted)."""
    parts = [*module.split("."), *([name] if name else [])]
    return any(part.startswith("_") and not part.startswith("__") for part in parts)


def _layer_rule(layer: str, target: str, target_module: str, name: str) -> str | None:
    """Return why importing ``name`` from ``target_module`` (layer ``target``) breaks G8, or None."""
    if layer == "wrapper":
        if target in CORE:
            return f"a wrapper imports the core module {target_module}"
        if _private(target_module, ""):
            return f"a wrapper imports the private module {target_module}"
        if _private("", name) and target != "wrapper":  # a wrapper split in modules shares its own parts
            return f"a wrapper imports the private name {target_module}.{name}"
        return None
    if target == "wrapper":
        return f"{layer} imports the wrapper {target_module}"
    if layer in CORE and target in ORDER and target not in CORE:
        return f"{layer} imports {target} module {target_module}"
    return None


def layer_imports(unit: Unit, layers: Mapping[str, str], package: str) -> list[Finding]:
    """G8: return the imports that go the wrong way between the core, orchestration and wrappers."""
    layer = layers.get(unit.module or "", "")
    findings = set()
    if unit.module and not layer:  # unclassified: no rule can be checked on it (audit F21)
        findings.add(Finding("G8", unit.name, "<imports>", "no layer", 1,
                             f"{unit.name}: {unit.module} has no layer in [tool.morphobricks.code-rules.layers]"))
    for target_module, name, line in imported_modules(unit, package):
        module = f"{target_module}.{name}" if f"{target_module}.{name}" in layers else target_module
        target = layers.get(module)
        if target is None or module == unit.module:
            continue
        imported_name = name if module == target_module else ""
        reason = _layer_rule(layer, target, module, imported_name)
        if reason:
            shown = module + (f".{imported_name}" if imported_name.startswith("_") else "")
            findings.add(Finding("G8", unit.name, "<imports>", f"imports {shown}", 1, f"{unit.name}:{line}: {reason}"))
    return sorted(findings, key=lambda finding: finding.key)


# --- G9: thin wrappers -------------------------------------------------------------------


def _layer_of(module: str, layers: Mapping[str, str]) -> str:
    """Return the layer of ``module``, or of the nearest package above it that has one."""
    parts = module.split(".")
    for end in range(len(parts), 0, -1):
        layer = layers.get(".".join(parts[:end]))
        if layer:
            return layer
    return ""


def _import_problems(tree: ast.AST, allowed: Sequence[str], package: str,
                     layers: Mapping[str, str] | None = None) -> Iterator[str]:
    """Yield the imports outside the public API, the standard library and the display helpers (G9).

    With ``layers``, a cell's import of a core module (``pure`` or ``io``) is refused too: a
    notebook calls one orchestration function (ADR 0014 S5 as decided on 6 December 2026, audit
    F24). The package root is its public API and is not resolved further.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] if not node.level else [f"{package}.<relative>"]
            if names[0].split(".")[0] == package and not _private(names[0], ""):
                for alias in node.names:
                    if _private("", alias.name):  # the public API only
                        yield f"imports the private name {names[0]}.{alias.name}"
        else:
            continue
        for name in names:
            if name.split(".")[0] == package and _private(name, ""):
                yield f"imports the private module {name}"
                continue
            if layers is not None and name != package and name.split(".")[0] == package \
                    and _layer_of(name, layers) in CORE:
                yield f"imports the core module {name}"
                continue
            top = name.split(".")[0]
            if name == package or top in sys.stdlib_module_names or top == "__future__" or any(
                    name == a or name.startswith(a + ".") for a in allowed):
                continue
            yield f"imports {name}"


def _numerical_calls(tree: ast.AST, aliases: Mapping[str, str], display: Sequence[str]) -> Iterator[str]:
    """Yield the calls into numerical modules, or of G4 primitives, other than the display calls (G9)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = dotted(node.func, aliases)
            found = primitive(node, aliases, ())
            if name.split(".")[0] in NUMERICAL_MODULES and name not in display:
                yield f"calls {name}"
            elif found:
                yield f"calls {found}"


LOGIC = {ast.FunctionDef: "def", ast.AsyncFunctionDef: "def", ast.ClassDef: "class", ast.Lambda: "lambda",
         ast.For: "loop", ast.AsyncFor: "loop", ast.While: "loop", ast.ListComp: "comprehension",
         ast.SetComp: "comprehension", ast.DictComp: "comprehension", ast.GeneratorExp: "comprehension",
         ast.Raise: "own refusal (raise)"}
"""What a wrapper may not hold (G9; own refusals by S1)."""


def _logic(tree: ast.AST) -> Iterator[str]:
    """Yield the definitions, loops and own refusals in ``tree``."""
    for node in ast.walk(tree):
        kind = LOGIC.get(type(node))
        if kind:
            yield kind


def code_lines(text: str) -> int:
    """Return the number of lines that are neither blank, comments nor IPython magics."""
    return sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith(("#", "%", "!")))


def thin_cell(unit: Unit, allowed: Sequence[str], display: Sequence[str], package: str,
              limits: Limits = Limits(), layers: Mapping[str, str] | None = None) -> list[Finding]:
    """G9: return what makes a notebook cell more than parameters, one call and a display."""
    aliases = import_aliases(unit)
    kinds = Counter([*_logic(unit.tree), *_import_problems(unit.tree, allowed, package, layers),
                     *_numerical_calls(unit.tree, aliases, display)])
    findings = [_finding("G9", unit.name, kind, count, f"{unit.name}: {kind} ({count}x)")
                for kind, count in sorted(kinds.items())]
    lines = code_lines(unit.text)
    if lines > limits.max_cell_lines:
        findings.append(_finding("G9", unit.name, "lines", lines,
                                 f"{unit.name}: {lines} code lines (at most {limits.max_cell_lines})"))
    return findings


def thin_command(unit: Unit, command: str, forbidden: Sequence[str], limits: Limits = Limits(),
                 display: Sequence[str] = ()) -> list[Finding]:
    """G9: return what makes a CLI command more than parsing, one orchestration call and a report.

    Like a cell, a command may not compute: a call into a numerical module (other than the display
    calls) or of a G4 primitive is a finding.

    The command module's own imports of ``forbidden`` modules (numerical or file-format libraries)
    are reported once per module, under the function ``<imports>``.
    """
    findings = []
    for node in unit.tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == command:
            location = f"{unit.name}::{command}"
            statements = sum(isinstance(n, ast.stmt) for stmt in node.body for n in ast.walk(stmt))
            if statements > limits.max_command_statements:
                findings.append(_finding("G9", location, "statements", statements,
                                         f"{location}: {statements} statements (at most "
                                         f"{limits.max_command_statements})"))
            aliases = import_aliases(unit)
            forwarded = _forwarding_raises(node, aliases)
            kinds = Counter([*(k for stmt in node.body for k in _logic(stmt)),
                             *(k for stmt in node.body for k in _numerical_calls(stmt, aliases, display))])
            kinds["own refusal (raise)"] -= len(forwarded)
            for kind, count in sorted(kinds.items()):
                if count > 0:
                    findings.append(_finding("G9", location, kind, count, f"{location}: {kind} ({count}x)"))
    return findings


def _forwarding_raises(function: ast.AST, aliases: Mapping[str, str]) -> list[ast.Raise]:
    """Return the raises a command may hold: an exit (``SystemExit``), and a re-raise or conversion in an ``except``.

    A CLI turns a refusal into an exit code; a new refusal of its own (``raise ValueError`` outside
    a handler) is the orchestration's to make (S1, audit F26).
    """
    handled = {id(node) for handler in ast.walk(function) if isinstance(handler, ast.ExceptHandler)
               for node in ast.walk(handler) if isinstance(node, ast.Raise)}
    allowed = []
    for node in ast.walk(function):
        if not isinstance(node, ast.Raise):
            continue
        target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        if node.exc is None or id(node) in handled or (
                target is not None and dotted(target, aliases).rsplit(".", 1)[-1] == "SystemExit"):
            allowed.append(node)
    return allowed


def forbidden_imports(unit: Unit, forbidden: Sequence[str]) -> list[Finding]:
    """G9: return a wrapper module's imports of numerical or file-format libraries."""
    found: Counter[str] = Counter()
    for node in ast.walk(unit.tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            found.update(name for name in names if name.split(".")[0] in forbidden)
    return [Finding("G9", unit.name, "<imports>", f"imports {name}", count, f"{unit.name}: a wrapper imports {name}")
            for name, count in sorted(found.items())]
