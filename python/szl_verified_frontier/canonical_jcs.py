"""RFC 8785 (JCS) canonical JSON, vendored with no third-party imports.

This module is additive. It does not change receipt_sha256: existing
receipts and prior_receipt links remain verifiable under the legacy
algorithm. New receipts may opt into receipt_sha256_jcs.

The encoder fails closed for values that cannot have one interoperable
serialization. JSON numbers use the ECMAScript-compatible shortest form that
RFC 8785 requires, and object keys are ordered by UTF-16 code units.

Values nested more than 128 levels deep are refused. RFC 8785 sets no limit,
but the Rust receipt reader (rust/src/receipt.rs) stops at 128, so a digest of
anything deeper could be issued here and never confirmed there. Levels are
counted as the reader counts them: the outermost value is level 1, and every
value inside an array or object, scalars included, is one level deeper. The
legacy receipt_sha256 does not use this module and has no such limit.
"""
from __future__ import annotations

import decimal
import hashlib
import math


class CanonicalisationError(ValueError):
    """Raised when a value has no exact RFC 8785 serialisation."""


# I-JSON's interoperable integer range. Rejecting larger Python ints avoids
# silently producing a digest that another IEEE-754 implementation cannot
# reproduce.
_MAX_SAFE_INTEGER = 2**53 - 1

# Must equal the depth limit of Parser::value in rust/src/receipt.rs.
_MAX_NESTING = 128

_ESCAPES = {
    0x08: "\\b",
    0x09: "\\t",
    0x0A: "\\n",
    0x0C: "\\f",
    0x0D: "\\r",
    0x22: '\\"',
    0x5C: "\\\\",
}


def _string(value: str) -> str:
    out = ['"']
    for character in value:
        code = ord(character)
        if code in _ESCAPES:
            out.append(_ESCAPES[code])
        elif code < 0x20:
            out.append("\\u%04x" % code)
        elif 0xD800 <= code <= 0xDFFF:
            raise CanonicalisationError(
                "lone surrogate U+%04X has no canonical UTF-8 form" % code
            )
        else:
            out.append(character)
    out.append('"')
    return "".join(out)


def number(value) -> str:
    """Return the RFC 8785 / ECMAScript JSON number representation."""
    if isinstance(value, bool):
        raise CanonicalisationError("bool is not a number in this position")
    if isinstance(value, int):
        if abs(value) > _MAX_SAFE_INTEGER:
            raise CanonicalisationError(
                "integer exceeds interoperable IEEE-754 range"
            )
        return str(value)
    if not isinstance(value, float):
        raise CanonicalisationError("unsupported numeric type %r" % (type(value),))
    if math.isnan(value) or math.isinf(value):
        raise CanonicalisationError("NaN and Infinity have no JSON representation")
    if value == 0.0:
        return "0"  # ECMAScript renders both +0 and -0 as "0"

    sign = "-" if value < 0 else ""
    _, digit_tuple, exponent = decimal.Decimal(repr(abs(value))).as_tuple()
    raw = "".join(str(digit) for digit in digit_tuple)
    digits = raw.rstrip("0")
    exponent += len(raw) - len(digits)
    decimal_position = len(digits) + exponent

    # ECMAScript uses fixed notation for 1e-6 <= abs(x) < 1e21.
    if -6 < decimal_position <= 21:
        if decimal_position <= 0:
            return sign + "0." + "0" * (-decimal_position) + digits
        if decimal_position >= len(digits):
            return sign + digits + "0" * (decimal_position - len(digits))
        return (
            sign
            + digits[:decimal_position]
            + "."
            + digits[decimal_position:]
        )

    mantissa = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
    exponent_value = decimal_position - 1
    exponent_sign = "+" if exponent_value >= 0 else "-"
    return sign + mantissa + "e" + exponent_sign + str(abs(exponent_value))


def encode(value) -> str:
    return _encode(value, 1)


def _encode(value, level) -> str:
    if level > _MAX_NESTING:
        raise CanonicalisationError(
            "nesting exceeds %d levels" % _MAX_NESTING
        )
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
        return "[" + ",".join(_encode(item, level + 1) for item in value) + "]"
    if isinstance(value, dict):
        for key in value:
            if not isinstance(key, str):
                raise CanonicalisationError("object key %r is not a string" % (key,))
        try:
            ordered = sorted(value, key=lambda key: key.encode("utf-16-be"))
        except UnicodeEncodeError:
            raise CanonicalisationError("object key contains a lone surrogate") from None
        return "{" + ",".join(
            _string(key) + ":" + _encode(value[key], level + 1) for key in ordered
        ) + "}"
    raise CanonicalisationError("unsupported type %r" % (type(value),))


def dumpb(value) -> bytes:
    return encode(value).encode("utf-8")


def sha256_of(value) -> str:
    return hashlib.sha256(dumpb(value)).hexdigest()
