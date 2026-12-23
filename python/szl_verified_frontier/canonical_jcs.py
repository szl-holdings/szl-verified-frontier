"""RFC 8785 (JCS) canonical JSON, vendored with no third-party imports.

Why this module exists
----------------------
`emit_receipt.receipt_sha256` serialises with
`json.dumps(receipt, sort_keys=True, separators=(",", ":"))`, which is *not*
RFC 8785. It differs on integral floats (1.0 -> "1.0" instead of "1"),
exponent form (1e-9 -> "1e-09" instead of "1e-9"), negative zero
(-0.0 instead of 0), and non-ASCII strings (escaped instead of UTF-8 literal).
Any independent implementation in another language therefore computes a
different digest for the same receipt.

This module is additive. It does not change `receipt_sha256`, so every receipt
already written and every `prior_receipt` link stays verifiable under the legacy
function. New receipts should be written with `receipt_sha256_jcs`.

Fail-closed: a value with no exact canonical form raises CanonicalisationError
rather than being rendered approximately.
"""
from __future__ import annotations

import decimal
import hashlib
import math


class CanonicalisationError(ValueError):
    """Raised when a value has no exact RFC 8785 serialisation."""


_ESCAPES = {
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
    0x22: '\\"',
    0x5C: "\\\\",
}


def _string(value):
    out = ['"']
    for character in value:
        code = ord(character)
        if code in _ESCAPES:
            out.append(_ESCAPES[code])
        elif code < 0x20:
            out.append("\\u%04x" % code)
        elif code < 0x7F:
            out.append(character)
        else:
            if 0xD800 <= code <= 0xDFFF:
                raise CanonicalisationError(
                    "lone surrogate U+%04X has no canonical UTF-8 form" % code
                )
            out.append(character)
    out.append('"')
    return "".join(out)


def number(value):
    """ECMAScript Number::toString, which RFC 8785 adopts for JSON numbers."""
    if isinstance(value, bool):
        raise CanonicalisationError("bool is not a number in this position")
    if isinstance(value, int):
        return str(value)
    if not isinstance(value, float):
        raise CanonicalisationError("unsupported numeric type %r" % (type(value),))
    if math.isnan(value) or math.isinf(value):
        raise CanonicalisationError("NaN and Infinity have no JSON representation")
    if value == 0.0:
        return "0"  # covers -0.0: ECMAScript renders it "0"
    sign = "-" if value < 0 else ""
    _, digit_tuple, exponent = decimal.Decimal(repr(abs(value))).as_tuple()
    raw = "".join(str(d) for d in digit_tuple)
    digits = raw.rstrip("0")
    exponent += len(raw) - len(digits)
    n = len(digits) + exponent
    if -6 < n <= 21:
        if n <= 0:
            return sign + "0." + "0" * (-n) + digits
        if n >= len(digits):
            return sign + digits + "0" * (n - len(digits))
        return sign + digits[:n] + "." + digits[n:]
    mantissa = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
    e = n - 1
    return sign + mantissa + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def encode(value):
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _string(value)
    if isinstance(value, (int, float)):
        return number(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(encode(item) for item in value) + "]"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise CanonicalisationError("object key %r is not a string" % (key,))
        ordered = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(
            _string(k) + ":" + encode(value[k]) for k in ordered
        ) + "}"
    raise CanonicalisationError("unsupported type %r" % (type(value),))


def dumpb(value):
    return encode(value).encode("utf-8")


def sha256_of(value):
    return hashlib.sha256(dumpb(value)).hexdigest()
