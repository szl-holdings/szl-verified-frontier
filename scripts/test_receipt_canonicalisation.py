#!/usr/bin/env python3
"""Executable proof for legacy and RFC 8785 receipt digests.

Run: python -S scripts/test_receipt_canonicalisation.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "python",
    ),
)

from szl_verified_frontier import canonical_jcs as J  # noqa: E402
from szl_verified_frontier import emit_receipt as E  # noqa: E402


# (value, RFC 8785 / ECMAScript expected text, why it is in the list)
SERIALISATION_VECTORS = [
    ({}, "{}", "empty object"),
    ({"score": 1.0}, '{"score":1}', "integral float loses its .0"),
    ({"eps": 1e-9}, '{"eps":1e-9}', "exponent loses its leading zero"),
    ({"eps": 1e-7}, '{"eps":1e-7}', "exponent boundary stays exponential"),
    ({"eps": 1e-6}, '{"eps":0.000001}', "boundary 1e-6 switches to fixed form"),
    ({"d": -0.0}, '{"d":0}', "negative zero has no sign"),
    ({"n": 1e20}, '{"n":100000000000000000000}', "1e20 is a 21-digit integer"),
    ({"n": 1e21}, '{"n":1e+21}', "1e21 switches to exponent form"),
    ({"n": 5e-324}, '{"n":5e-324}', "smallest positive subnormal"),
    (
        {"n": 1.7976931348623157e308},
        '{"n":1.7976931348623157e+308}',
        "largest finite binary64",
    ),
    ({"n": -1.2345678901234567}, '{"n":-1.2345678901234567}', "negative round-trip"),
    ({"a": "café"}, '{"a":"café"}', "non-ASCII stays UTF-8 literal"),
    ({"\u00e9": 1, "z": 2}, '{"z":2,"é":1}', "keys sort by UTF-16 code units"),
    ({"\U00010000": 1, "\ue000": 2}, '{"\U00010000":1,"\ue000":2}', "supplementary keys sort before BMP private-use keys"),
    ({"s": "\x00\x1f\n"}, '{"s":"\\u0000\\u001f\\n"}', "control characters escape"),
]

# Digests for one receipt, pinned so that neither function can drift unnoticed.
DIGEST_RECEIPT = {
    "schema": "szl-receipt/v1",
    "kind": "check",
    "contract_id": "cof.sensitivity.v1",
    "kernel_version": 1,
    "result": {"score": 1.0, "delta": -0.0},
    "tolerances": {"abs": 1e-9},
    "assumptions": ["café"],
    "prior_receipt": None,
}
LEGACY_SHA256 = (
    "3ef3397fe01d157e56f12b77ef637c758bab8c3d77f846a04d2881a62160a6a2"
)
JCS_SHA256 = (
    "86c980b7f27f28acc048b417f1ff18dd7969f3db594b241b4d4729ac18be011e"
)


ASCII_RECEIPT = {
    "schema": "szl-receipt/v1",
    "kind": "check",
    "contract_id": "cof.sensitivity.v1",
    "kernel_version": 1,
    "result": {"score": 1, "delta": 0},
    "tolerances": {"abs": 1},
    "assumptions": ["ascii"],
    "prior_receipt": None,
}
ASCII_SHA256 = (
    "c987904fa2270f7cdd8220ae8f1520e4053cc418b7c05086f5eaf5a285c9337d"
)


def _must_raise(call, label):
    try:
        call()
    except J.CanonicalisationError:
        return
    raise AssertionError("%s was accepted instead of rejected" % label)


def main() -> int:
    failures = []

    for value, expected, why in SERIALISATION_VECTORS:
        got = J.encode(value)
        if got != expected:
            failures.append(
                "serialisation: %s -> %r, expected %r" % (why, got, expected)
            )

    for value, label in (
        (float("nan"), "NaN"),
        (float("inf"), "Infinity"),
        (-float("inf"), "-Infinity"),
        (2**53, "integer outside safe range"),
        ("\ud800", "lone surrogate"),
        ({"\ud800": 1}, "lone high surrogate in key"),
        ({"outer": {"\udfff": 1}}, "lone low surrogate in nested key"),
        ({1: "value"}, "non-string key"),
    ):
        try:
            _must_raise(lambda value=value: J.encode(value), label)
        except AssertionError as exc:
            failures.append(str(exc))

    legacy = E.receipt_sha256(DIGEST_RECEIPT)
    if legacy != LEGACY_SHA256:
        failures.append(
            "legacy digest moved: %s (expected %s)" % (legacy, LEGACY_SHA256)
        )

    jcs = E.receipt_sha256_jcs(DIGEST_RECEIPT)
    if jcs != JCS_SHA256:
        failures.append("jcs digest moved: %s (expected %s)" % (jcs, JCS_SHA256))

    if legacy == jcs:
        failures.append(
            "the two digests agree, so this receipt no longer demonstrates divergence"
        )

    ascii_legacy = E.receipt_sha256(ASCII_RECEIPT)
    ascii_jcs = E.receipt_sha256_jcs(ASCII_RECEIPT)
    if ascii_legacy != ASCII_SHA256 or ascii_jcs != ASCII_SHA256:
        failures.append("ASCII/integer negative control does not match its digest")

    evidence_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "audit", "quartet-evidence-20261223.json",
    )
    with open(evidence_path, encoding="utf-8") as stream:
        evidence = json.load(stream)
    control = next(
        case for case in evidence["divergence"]["cases"]
        if case["case"] == "C1_ascii_int_only"
    )
    if (control["receipt"] != ASCII_RECEIPT
            or control["estate_sha256"] != ascii_legacy
            or control["jcs_sha256"] != ascii_jcs
            or not control["note"].startswith("MATCHES")):
        failures.append("audit ASCII/integer control is not reproducible and honest")

    print("serialisation vectors: %d" % len(SERIALISATION_VECTORS))
    print("legacy sha256 : %s" % legacy)
    print("jcs    sha256 : %s" % jcs)
    if failures:
        print()
        for line in failures:
            print("FAIL " + line)
        return 1
    print()
    print(
        "PASS: JCS vectors, fail-closed rejects, legacy digest, and divergence verified"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
