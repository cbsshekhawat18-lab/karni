"""A design's JavaScript, read just enough to move it: tokens, statements, string maps.

The import never runs a design's scripts. It reads them to split a
single-file site (:mod:`karni_cli.design.single`). That needs the tokens
(so a ``;`` inside a string is not the end of a statement), the top-level
statements, and the object literals that map names to strings
(``var titles = {home: "Welcome", about: "About us"}``). The tokenizer
follows the usual rule for a ``/``: it starts a regular expression after an
operator, an opening bracket, a comma or a keyword such as ``return``, and
divides after a value.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Final

__all__ = [
    "Statement",
    "Token",
    "literal",
    "statements",
    "string_maps",
    "string_value",
    "tokenize",
]

_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_NUMBER = re.compile(r"(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)n?")
_PUNCT = re.compile(
    r">>>=|\.\.\.|===|!==|\*\*=|<<=|>>=|>>>|&&=|\|\|=|\?\?=|=>|==|!=|<=|>=|&&|\|\||\?\?|\?\."
    r"|\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|\*\*|<<|>>|[{}()\[\];,<>+\-*/%&|^!~?:=.@#]"
)
#: Keywords after which a ``/`` starts a regular expression.
_BEFORE_REGEX: Final = frozenset(
    {
        "return",
        "typeof",
        "instanceof",
        "in",
        "of",
        "new",
        "delete",
        "void",
        "throw",
        "case",
        "do",
        "else",
        "yield",
        "await",
    }
)
#: Words that continue the statement before them on a new line.
_CONTINUING: Final = frozenset({"in", "of", "instanceof", "else", "catch", "finally", "while"})
#: Words that start a statement rather than continue an expression.
_STATEMENT_WORDS: Final = frozenset(
    {
        "var",
        "let",
        "const",
        "function",
        "class",
        "if",
        "for",
        "while",
        "do",
        "return",
        "switch",
        "try",
        "throw",
        "break",
        "continue",
        "async",
    }
)


@dataclass(frozen=True)
class Token:
    """One token: ``kind`` is ident, number, string, template, regex, punct, comment or space."""

    kind: str
    text: str
    start: int
    end: int

    @property
    def significant(self) -> bool:
        return self.kind not in ("comment", "space")


def _string_end(source: str, start: int, quote: str) -> int:
    i = start + 1
    while i < len(source):
        char = source[i]
        if char == "\\":
            i += 2
            continue
        if char == quote:
            return i + 1
        if char == "\n" and quote != "`":
            return i  # an unterminated string ends at the line
        if quote == "`" and source.startswith("${", i):
            i = _template_expression_end(source, i + 2)
            continue
        i += 1
    return len(source)


def _template_expression_end(source: str, start: int) -> int:
    depth = 1
    i = start
    while i < len(source) and depth:
        char = source[i]
        if char in "'\"`":
            i = _string_end(source, i, char)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        i += 1
    return i


def _regex_end(source: str, start: int) -> int:
    i = start + 1
    in_class = False
    while i < len(source):
        char = source[i]
        if char == "\\":
            i += 2
            continue
        if char == "\n":
            return i
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            i += 1
            while i < len(source) and (source[i].isalnum() or source[i] == "_"):
                i += 1
            return i
        i += 1
    return len(source)


def _regex_allowed(previous: Token | None) -> bool:
    if previous is None:
        return True
    if previous.kind in ("number", "string", "template", "regex"):
        return False
    if previous.kind == "ident":
        return previous.text in _BEFORE_REGEX
    return previous.text not in (")", "]", "}", "++", "--")


def tokenize(source: str) -> list[Token]:
    """Every token of ``source``, in order: joined, they give the source back."""
    tokens: list[Token] = []
    previous: Token | None = None
    i = 0
    while i < len(source):
        char = source[i]
        if char.isspace():
            end = i + 1
            while end < len(source) and source[end].isspace():
                end += 1
            kind = "space"
        elif source.startswith("//", i) or source.startswith("<!--", i):
            newline = source.find("\n", i)
            end = len(source) if newline == -1 else newline
            kind = "comment"
        elif source.startswith("/*", i):
            close = source.find("*/", i + 2)
            end = len(source) if close == -1 else close + 2
            kind = "comment"
        elif char in "'\"":
            end = _string_end(source, i, char)
            kind = "string"
        elif char == "`":
            end = _string_end(source, i, char)
            kind = "template"
        elif char == "/" and _regex_allowed(previous):
            end = _regex_end(source, i)
            kind = "regex"
        elif match := _IDENT.match(source, i):
            end = match.end()
            kind = "ident"
        elif match := _NUMBER.match(source, i):
            end = match.end()
            kind = "number"
        elif match := _PUNCT.match(source, i):
            end = match.end()
            kind = "punct"
        else:
            end = i + 1
            kind = "punct"
        token = Token(kind, source[i:end], i, end)
        tokens.append(token)
        if token.significant:
            previous = token
        i = end
    return tokens


def string_value(text: str) -> str | None:
    """The value of a JavaScript string literal token (``'It\\'s'``), or ``None``."""
    if len(text) < 2 or text[0] not in "'\"" or text[-1] != text[0]:
        return None
    body = text[1:-1]
    out: list[str] = []
    i = 0
    escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
    while i < len(body):
        char = body[i]
        if char != "\\" or i + 1 == len(body):
            out.append(char)
            i += 1
            continue
        nxt = body[i + 1]
        if nxt == "u" and body[i + 2 : i + 3] == "{":
            close = body.find("}", i + 3)
            if close == -1:
                return None
            out.append(chr(int(body[i + 3 : close], 16)))
            i = close + 1
        elif nxt == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2 : i + 6]):
            out.append(chr(int(body[i + 2 : i + 6], 16)))
            i += 6
        elif nxt == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", body[i + 2 : i + 4]):
            out.append(chr(int(body[i + 2 : i + 4], 16)))
            i += 4
        elif nxt == "\n":
            i += 2
        else:
            out.append(escapes.get(nxt, nxt))
            i += 2
    return "".join(out)


def literal(value: str) -> str:
    """``value`` as a JavaScript string literal (JSON's form is one)."""
    return json.dumps(value, ensure_ascii=False)


@dataclass
class Statement:
    """A top-level statement: its significant tokens and its span in the source."""

    tokens: list[Token]
    start: int
    end: int

    @property
    def first(self) -> str:
        return self.tokens[0].text if self.tokens else ""


def statements(tokens: list[Token]) -> list[Statement]:
    """The top-level statements of a script, each with its span (the ``;`` included).

    A statement ends at a ``;`` outside brackets, at the ``}`` that closes a
    function or class declaration, or at a line break after which the next
    token starts a new statement (the automatic semicolon a designer relies on).
    """
    found: list[Statement] = []
    current: list[Token] = []
    depth = 0
    declaration = False
    entered = False
    newline = False

    def close(end: int) -> None:
        nonlocal current, declaration, entered
        if current:
            found.append(Statement(current, current[0].start, end))
        current = []
        declaration = False
        entered = False

    for token in tokens:
        if not token.significant:
            if depth == 0 and "\n" in token.text:
                newline = True
            continue
        if current and depth == 0 and newline and _new_statement(current[-1], token):
            close(current[-1].end)
        newline = False
        if not current and token.text == ";":
            continue
        if not current:
            declaration = token.text in ("function", "class") or token.text == "async"
        current.append(token)
        if token.text in ("(", "[", "{"):
            depth += 1
            if token.text == "{":
                entered = True
        elif token.text in (")", "]", "}"):
            depth = max(0, depth - 1)
            if depth == 0 and token.text == "}" and declaration and entered:
                close(token.end)
                continue
        if depth == 0 and token.text == ";":
            close(token.end)
    if current:
        close(current[-1].end)
    return found


def _new_statement(previous: Token, token: Token) -> bool:
    """Whether a line break between ``previous`` and ``token`` ends a statement.

    A statement word always starts one, unless the line ended in an operator.
    Any other name does when the line ended in a value: two values side by
    side are never one expression.
    """
    if token.kind != "ident" or token.text in _CONTINUING:
        return False
    if token.text in _STATEMENT_WORDS:
        return previous.text not in ("=", "+", "-", "(", ",", ".", "?", ":", "&&", "||")
    if previous.kind in ("number", "string", "template", "regex"):
        return True
    if previous.kind == "ident":
        return previous.text not in _BEFORE_REGEX
    return previous.text in (")", "]", "}")


def string_maps(tokens: list[Token]) -> list[tuple[int, int, dict[str, str], str]]:
    """Object literals whose every value is a string: ``(start, end, map, variable)``.

    ``variable`` is the name the literal is assigned to (``var titles = {...}``),
    or ``""``. Keys are names, strings or numbers.
    """
    significant = [token for token in tokens if token.significant]
    found: list[tuple[int, int, dict[str, str], str]] = []
    for index, token in enumerate(significant):
        if token.text != "{":
            continue
        values: dict[str, str] = {}
        i = index + 1
        ok = False
        while i < len(significant):
            key = significant[i]
            if key.text == "}" and not values:
                break
            if key.kind == "ident" or key.kind == "number":
                name = key.text
            elif key.kind == "string":
                parsed = string_value(key.text)
                if parsed is None:
                    break
                name = parsed
            else:
                break
            if i + 2 >= len(significant) or significant[i + 1].text != ":":
                break
            value = significant[i + 2]
            parsed_value = string_value(value.text) if value.kind == "string" else None
            if parsed_value is None:
                break
            values[name] = parsed_value
            after = significant[i + 3] if i + 3 < len(significant) else None
            if after is None:
                break
            if after.text == "}":
                ok = True
                i += 3
                break
            if after.text != ",":
                break
            i += 4
            if i < len(significant) and significant[i].text == "}":
                ok = True
                break
        if not ok or not values:
            continue
        variable = ""
        if (
            index >= 2
            and significant[index - 1].text in ("=", ":")
            and significant[index - 2].kind == "ident"
        ):
            variable = significant[index - 2].text
        found.append((token.start, significant[i].end, values, variable))
    return found
