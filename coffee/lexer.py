"""Tokenizer for COFFEE v0.1. Standard library only, fail-closed."""

import re

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>[\s]+)
  | (?P<comment>\#[^\n]*)
  | (?P<number>[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)
  | (?P<unit>[A-Za-z]+(?:/[A-Za-z0-9]+)+)
  | (?P<name>[A-Za-z_][A-Za-z0-9_\-]*)
  | (?P<lbrace>\{)
  | (?P<rbrace>\})
  | (?P<colon>:)
  | (?P<comma>,)
    """,
    re.VERBOSE,
)

# Units are annotations in v0.1 (values are SI); whitelisted per property.
KNOWN_UNITS = {
    "kg/m3", "m/s", "m", "Hz", "kg", "s", "Pa",
    "kg/m2", "MPa", "GPa", "kg/ms2",
}

# Single-word unit spellings. A name matching one of these directly after a
# NUMBER token is lexed as a unit (deterministic, whitelisted, fail-closed:
# anything else after a number is a syntax error at parse time).
SINGLE_WORD_UNITS = {"m", "Hz", "kHz", "s", "ms", "kg", "g", "Pa", "MPa", "GPa", "K", "dB"}


class CoffeeSyntaxError(Exception):
    """Raised on any lexical or syntactic problem. Fail-closed."""


class Token:
    __slots__ = ("kind", "value", "line", "col")

    def __init__(self, kind, value, line, col):
        self.kind = kind
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):  # pragma: no cover - debug aid
        return "Token(%s, %r, L%s)" % (self.kind, self.value, self.line)


def tokenize(source):
    """Tokenize COFFEE source. Raises CoffeeSyntaxError on bad input."""
    if not isinstance(source, str):
        raise CoffeeSyntaxError("source must be a string")
    tokens = []
    pos = 0
    line = 1
    line_start = 0
    n = len(source)
    while pos < n:
        m = _TOKEN_RE.match(source, pos)
        if m is None:
            col = pos - line_start + 1
            raise CoffeeSyntaxError(
                "unexpected character %r at line %d, col %d" % (source[pos], line, col)
            )
        kind = m.lastgroup
        text = m.group()
        if kind == "ws":
            if "\n" in text:
                line += text.count("\n")
                line_start = m.end() - (len(text) - text.rfind("\n") - 1)
        elif kind == "comment":
            pass
        else:
            if kind == "name" and tokens and tokens[-1].kind == "number" and text in SINGLE_WORD_UNITS:
                kind = "unit"
            tokens.append(Token(kind, text, line, pos - line_start + 1))
        pos = m.end()
    tokens.append(Token("eof", "", line, pos - line_start + 1))
    return tokens
