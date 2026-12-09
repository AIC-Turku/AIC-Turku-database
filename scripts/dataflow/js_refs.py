"""Named functions of the browser scripts and the code that reads each one.

A small tokenizer is enough here: the scripts are plain ES2020 without a build
step. A function is a ``function name(...)`` declaration or a ``const name =``
function or arrow; code outside every named function (an IIFE, a callback, an
event handler) is the file's ``<top>`` scope, which runs when the page loads.
The virtual-microscope runtime hands its functions to the app through the object
its factory returns; such a function is read where another script names it as a
property (``VM.name``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from scripts.dataflow.python_refs import Scope

FLOW_ID = re.compile(r"Flow ([A-Z]{2,4}-\d{3})")
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_NUMBER = re.compile(r"\d[\w.]*")
_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^") | {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else",
    "yield", "await", "=>", "&&", "||", "??",
}
_PUNCT3 = ("===", "!==", "...", "**=", "<<=", ">>=", "&&=", "||=", "??=")
_PUNCT2 = ("=>", "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++", "--", "+=", "-=", "*=", "/=", "**")


@dataclass
class Token:
    """One token: identifier, punctuation, string, number or comment.  (Flow DFJ-001)"""

    kind: str
    value: str
    start: int
    line: int


@dataclass
class _Function:
    """A named function and the token range of its body.  (Flow DFJ-002)"""

    name: str
    start: int
    end: int
    line: int
    flow_id: str | None
    parent: _Function | None = None
    qual: str = ""
    children: list = field(default_factory=list)


def _skip_string(text: str, i: int) -> int:
    """Return the index just past the quoted string starting at ``i``.  (Flow DFJ-003)"""
    quote, i = text[i], i + 1
    while i < len(text) and text[i] != quote:
        i += 2 if text[i] == "\\" else 1
    return i + 1


def _skip_regex(text: str, i: int) -> int:
    """Return the index just past the regex literal starting at ``i``.  (Flow DFJ-004)"""
    i += 1
    in_class = False
    while i < len(text) and (text[i] != "/" or in_class):
        if text[i] == "\\":
            i += 1
        elif text[i] == "[":
            in_class = True
        elif text[i] == "]":
            in_class = False
        i += 1
    i += 1
    while i < len(text) and text[i].isalpha():
        i += 1
    return i


class _Lexer:
    """Split a script into tokens, entering ``${...}`` of template literals.  (Flow DFJ-005)"""

    def __init__(self, text: str) -> None:
        """(Flow DFJ-029)"""
        self.text = text
        self.tokens: list[Token] = []
        self.braces: list[int] = []

    def line(self, i: int) -> int:
        """Return the 1-based line of a character index.  (Flow DFJ-006)"""
        return self.text.count("\n", 0, i) + 1

    def run(self) -> list[Token]:
        """Tokenize the whole text.  (Flow DFJ-007)"""
        text, i = self.text, 0
        while i < len(text):
            ch = text[i]
            if ch.isspace():
                i += 1
            elif text.startswith("//", i) or text.startswith("/*", i):
                end = text.find("\n", i) if ch + text[i + 1] == "//" else text.find("*/", i) + 2
                end = len(text) if end <= 0 else end
                self._add("comment", i, end)
                i = end
            elif ch in "'\"":
                end = _skip_string(text, i)
                self._add("str", i, end)
                i = end
            elif ch == "`" or (ch == "}" and self.braces and self.braces[-1] == 0):
                i = self._template(i)
            else:
                i = self._other(i)
        return self.tokens

    def _add(self, kind: str, start: int, end: int) -> None:
        """Append one token.  (Flow DFJ-008)"""
        self.tokens.append(Token(kind, self.text[start:end], start, self.line(start)))

    def _template(self, i: int) -> int:
        """Read template text up to its end or the next ``${``.  (Flow DFJ-009)"""
        if self.text[i] == "}":
            self.braces.pop()
        start, i = i, i + 1
        while i < len(self.text) and self.text[i] != "`":
            if self.text[i] == "\\":
                i += 2
                continue
            if self.text.startswith("${", i):
                self._add("str", start, i + 2)
                self.braces.append(0)
                return i + 2
            i += 1
        self._add("str", start, i + 1)
        return i + 1

    def _significant(self) -> Token | None:
        """Return the last token that is not a comment.  (Flow DFJ-010)"""
        return next((t for t in reversed(self.tokens) if t.kind != "comment"), None)

    def _other(self, i: int) -> int:
        """Read an identifier, number, regex or punctuation.  (Flow DFJ-011)"""
        text = self.text
        for pattern, kind in ((_IDENT, "id"), (_NUMBER, "num")):
            found = pattern.match(text, i)
            if found:
                self._add(kind, i, found.end())
                return found.end()
        if text[i] == "/":
            previous = self._significant()
            if previous is None or previous.value in _REGEX_AFTER:
                end = _skip_regex(text, i)
                self._add("regex", i, end)
                return end
        width = 3 if text.startswith(_PUNCT3, i) else 2 if text.startswith(_PUNCT2, i) else 1
        if text[i] == "{" and self.braces:
            self.braces[-1] += 1
        elif text[i] == "}" and self.braces:
            self.braces[-1] -= 1
        self._add("punct", i, i + width)
        return i + width


def tokenize(text: str) -> list[Token]:
    """Return the tokens of a script.  (Flow DFJ-012)"""
    return _Lexer(text).run()


_OPEN = {"(": ")", "[": "]", "{": "}"}


def _bracket_walk(tokens: list[Token], i: int, expression: bool) -> int:
    """Walk brackets from ``i``: to the closing bracket, or to an expression's end.  (Flow DFJ-031)"""
    depth = 0
    for j in range(i, len(tokens)):
        value = tokens[j].value if tokens[j].kind == "punct" else ""
        if value in _OPEN:
            depth += 1
        elif value in _OPEN.values():
            if expression and depth == 0:
                return j - 1
            depth -= 1
            if not expression and depth == 0:
                return j
        elif expression and value in {";", ","} and depth == 0:
            return j - 1
    return len(tokens) - 1


def _match(tokens: list[Token], i: int) -> int:
    """Return the index of the bracket closing the one at ``i``.  (Flow DFJ-013)"""
    return _bracket_walk(tokens, i, expression=False)


def _expression_end(tokens: list[Token], i: int) -> int:
    """Return the last token of an arrow's expression body.  (Flow DFJ-014)"""
    return _bracket_walk(tokens, i, expression=True)


def _body_end(tokens: list[Token], i: int) -> int | None:
    """From a function's parameters at ``i``, return its last token.  (Flow DFJ-015)"""
    if tokens[i].value == "(":
        i = _match(tokens, i) + 1
    elif tokens[i].kind == "id":
        i += 1
    else:
        return None
    if i < len(tokens) and tokens[i].value == "=>":
        i += 1
    if i >= len(tokens):
        return None
    if tokens[i].value == "{":
        return _match(tokens, i)
    return _expression_end(tokens, i)


def _definition(tokens: list[Token], i: int) -> tuple[str, int, int] | None:
    """Return ``(name, params index, name index)`` if a named function starts at ``i``.  (Flow DFJ-016)"""
    value = tokens[i].value
    nxt = tokens[i + 1:i + 6]
    if value == "function" and len(nxt) >= 2 and nxt[0].kind == "id" and nxt[1].value == "(":
        return nxt[0].value, i + 2, i + 1
    if value not in {"const", "let", "var"} or len(nxt) < 3 or nxt[0].kind != "id" or nxt[1].value != "=":
        return None
    j = i + 3 + (tokens[i + 3].value == "async")
    if tokens[j].value == "function":
        k = j + 1 + (tokens[j + 1].kind == "id")
        return (nxt[0].value, k, i + 1) if tokens[k].value == "(" else None
    if tokens[j].value == "(" and tokens[_match(tokens, j) + 1].value == "=>":
        return nxt[0].value, j, i + 1
    if tokens[j].kind == "id" and tokens[j + 1].value == "=>":
        return nxt[0].value, j, i + 1
    return None


def _flow_id(comments: dict[int, str], line: int) -> str | None:
    """Return the Flow ID of the comment ending just above a definition.  (Flow DFJ-017)"""
    found = FLOW_ID.search(comments.get(line - 1, ""))
    return found.group(1) if found else None


def _functions(tokens: list[Token], comments: dict[int, str]) -> list[_Function]:
    """Find every named function and nest it in its enclosing one.  (Flow DFJ-018)"""
    found: list[_Function] = []
    for i in range(len(tokens) - 2):
        definition = _definition(tokens, i)
        if definition is None:
            continue
        name, params, name_index = definition
        end = _body_end(tokens, params)
        if end is not None:
            found.append(_Function(name, name_index, end, tokens[i].line, _flow_id(comments, tokens[i].line)))
    stack: list[_Function] = []
    for function in found:
        while stack and stack[-1].end < function.start:
            stack.pop()
        function.parent = stack[-1] if stack else None
        if function.parent:
            function.parent.children.append(function)
        function.qual = f"{function.parent.qual}.{function.name}" if function.parent else function.name
        stack.append(function)
    return found


def _export_range(tokens: list[Token]) -> tuple[int, int]:
    """Return the token range of a factory's final ``return { ... }``.  (Flow DFJ-019)"""
    for i in range(len(tokens) - 2, -1, -1):
        if tokens[i].value == "return" and tokens[i + 1].value == "{":
            return i + 1, _match(tokens, i + 1)
    return -1, -1


def _is_key(tokens: list[Token], i: int) -> bool:
    """Tell whether ``tokens[i]`` is an object key or a property name.  (Flow DFJ-020)"""
    before = tokens[i - 1].value if i else ""
    after = tokens[i + 1].value if i + 1 < len(tokens) else ""
    return before in {".", "?."} or (after == ":" and before in {"{", ","})


@dataclass
class _File:
    """One script: its tokens, functions and the scope owning each token.  (Flow DFJ-021)"""

    path: str
    tokens: list[Token]
    functions: list[_Function]
    keys: dict[int, str] = field(default_factory=dict)
    owner: list[str] = field(default_factory=list)


def _scan(path: str, text: str, kind: str, test: bool, scopes: dict[str, Scope]) -> _File:
    """Register the scopes of one script.  (Flow DFJ-022)"""
    raw = tokenize(text)
    comments = {t.line + t.value.count("\n"): t.value for t in raw if t.kind == "comment"}
    tokens = [t for t in raw if t.kind != "comment"]
    parsed = _File(path, tokens, _functions(tokens, comments))
    top = Scope(f"{path}:<top>", path, path, 1, kind, test=test)
    scopes[top.key] = top
    parsed.owner = [top.key] * len(tokens)
    for function in parsed.functions:
        key = f"{path}:{function.qual}"
        if key in scopes:
            key = f"{key}@{function.line}"
        doc = f"(Flow {function.flow_id})" if function.flow_id else None
        scopes[key] = Scope(key, path, path, function.line, "function", doc, test)
        parsed.keys[id(function)] = key
        parsed.owner[function.start:function.end + 1] = [key] * (function.end + 1 - function.start)
    return parsed


def _resolve(parsed: _File, name: str, index: int) -> str | None:
    """Return the innermost visible function called ``name``.  (Flow DFJ-023)"""
    best, depth = None, -1
    for function in parsed.functions:
        if function.name != name:
            continue
        parent = function.parent
        if parent is None or parent.start <= index <= parent.end:
            level = function.qual.count(".")
            if level > depth:
                best, depth = function, level
    return parsed.keys[id(best)] if best else None


def _read(parsed: _File, scopes: dict[str, Scope], exports: dict[str, str]) -> None:
    """Record every read in one script.  (Flow DFJ-024)"""
    names = {function.name for function in parsed.functions}
    skip = _export_range(parsed.tokens) if parsed.path.endswith("_runtime.js") else (-1, -1)
    starts = {function.start for function in parsed.functions}
    for function in parsed.functions:
        # A function expression (``return function name() {}``) is used where it stands.
        before = parsed.tokens[function.start - 2].value if function.start >= 2 else ";"
        if parsed.keys[id(function)] in exports.values():
            continue  # published or exported: read where another script names it
        if before not in {";", "{", "}"}:
            scopes[parsed.owner[function.start - 2]].reads.add(parsed.keys[id(function)])
    for i, token in enumerate(parsed.tokens):
        if token.kind != "id" or i in starts or skip[0] <= i <= skip[1]:
            continue
        reader = scopes[parsed.owner[i]]
        if _is_key(parsed.tokens, i):
            assigned = i + 1 < len(parsed.tokens) and parsed.tokens[i + 1].value == "="
            if parsed.tokens[i - 1].value in {".", "?."} and token.value in exports and not assigned:
                target = exports[token.value]
                if target != reader.key:
                    reader.reads.add(target)
            continue
        if token.value in names:
            target = _resolve(parsed, token.value, i)
            if target and target != reader.key:
                reader.reads.add(target)


def _exports(parsed: _File) -> dict[str, str]:
    """Return the runtime's exported names and the functions they are.  (Flow DFJ-025)"""
    start, end = _export_range(parsed.tokens)
    out = {}
    for i in range(max(start, 0), end + 1):
        token = parsed.tokens[i]
        if token.kind == "id":
            key = _resolve(parsed, token.value, i)
            if key:
                out[token.value] = key
    return out


def _published(parsed: _File) -> dict[str, str]:
    """Return functions a script publishes as ``window.name = function name()``.  (Flow DFJ-028)"""
    out = {}
    for function in parsed.functions:
        published = [t.value for t in parsed.tokens[max(function.start - 5, 0):function.start - 1]][-4:]
        if published[:2] == ["window", "."] and published[3:] == ["="]:
            out[published[2]] = parsed.keys[id(function)]
    return out


def collect(scripts: list[tuple[str, str, str]], tests: list[tuple[str, str]]) -> dict[str, Scope]:
    """Return the scopes of ``(path, text, kind)`` scripts with their reads.  (Flow DFJ-026)

    ``kind`` is ``"top"`` for a loaded script and ``"inline"`` for a ``<script>``
    block of a page template. ``tests`` are ``(path, text)`` of the Python tests
    that drive the scripts in Node; a function they name counts as test-read.
    """
    scopes: dict[str, Scope] = {}
    files = [_scan(path, text, kind, False, scopes) for path, text, kind in scripts]
    exports: dict[str, str] = {}
    for parsed in files:
        if parsed.path.endswith("_runtime.js"):
            exports.update(_exports(parsed))
        exports.update(_published(parsed))
    for parsed in files:
        _read(parsed, scopes, exports)
    by_name: dict[str, set[str]] = {}
    for key, scope in scopes.items():
        if scope.kind == "function":
            by_name.setdefault(key.rsplit(":", 1)[1].split(".")[-1].split("@")[0], set()).add(key)
    for path, text in tests:
        test = Scope(f"{path}:<js>", path, path, 1, "test", test=True)
        test.reads = {key for name in set(_IDENT.findall(text)) & set(by_name) for key in by_name[name]}
        scopes[test.key] = test
    return scopes


_SCRIPT = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.S)


def inline_scripts(path: str, text: str) -> list[tuple[str, str, str]]:
    """Return the executable ``<script>`` blocks of a page template.  (Flow DFJ-027)"""
    out = []
    for number, found in enumerate(_SCRIPT.finditer(text), start=1):
        attrs = found.group("attrs")
        if "src=" in attrs or "json" in attrs:
            continue
        # Jinja tags become zeros of the same shape, and the text before the block
        # becomes blank lines, so token lines are the template's own lines.
        body = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", lambda m: re.sub(r"[^\n]", "0", m.group()),
                      found.group("body"), flags=re.S)
        out.append((f"{path}#script{number}", "\n" * text.count("\n", 0, found.start("body")) + body, "inline"))
    return out
