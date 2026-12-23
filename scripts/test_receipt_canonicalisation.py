#!/usr/bin/env python3
"""Executable proof that receipt digests are not RFC 8785, and that the fix is.

Two claims are tested, and both must hold:

1. The vendored `canonical_jcs` serialises exactly as RFC 8785 requires, checked
   against ECMAScript Number::toString vectors. This is the claim that a Rust or
   Lean verifier depends on.
2. The legacy `emit_receipt.receipt_sha256` still produces the digest it always
   produced. That is deliberate: existing receipts and their prior_receipt links
   must stay verifiable, so the legacy function is pinned, not repaired.

Run: python -S scripts/test_receipt_canonicalisation.py
Exit 0 only when every vector matches.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python"))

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
    ({"a": "caf\u00e9"}, '{"a":"caf\u00e9"}', "non-ASCII stays UTF-8 literal"),
    ({"\u00e9": 1, "z": 2}, '{"z":2,"\u00e9":1}', "keys sort by UTF-16 code units"),
]

# Digests for one receipt, pinned so that neither function can drift unnoticed.
DIGEST_RECEIPT = {
    "schema": "szl-receipt/v1",
    "kind": "check",
    "contract_id": "cof.sensitivity.v1",
    "kernel_version": 1,
    "result": {"score": 1.0, "delta": -0.0},
    "tolerances": {"abs": 1e-9},
    "assumptions": ["caf\u00e9"],
    "prior_receipt": None,
}
LEGACY_SHA256 = "3ef3397fe01d157e56f12b77ef637c758bab8c3d77f846a04d2881a62160a6a2"
JCS_SHA256 = "86c980b7f27f28acc048b417f1ff18dd7969f3db594b241b4d4729ac18be011e"


def main() -> int:
    failures = []

    for value, expected, why in SERIALISATION_VECTORS:
        got = J.encode(value)
        if got != expected:
            failures.append("serialisation: %s -> %r, expected %r" % (why, got, expected))

    legacy = E.receipt_sha256(DIGEST_RECEIPT)
    if legacy != LEGACY_SHA256:
        failures.append("legacy digest moved: %s (expected %s)" % (legacy, LEGACY_SHA256))

    jcs = E.receipt_sha256_jcs(DIGEST_RECEIPT)
    if jcs != JCS_SHA256:
        failures.append("jcs digest moved: %s (expected %s)" % (jcs, JCS_SHA256))

    if legacy == jcs:
        failures.append("the two digests agree, so this receipt no longer demonstrates divergence")

    print("serialisation vectors: %d" % len(SERIALISATION_VECTORS))
    print("legacy sha256 : %s" % legacy)
    print("jcs    sha256 : %s" % jcs)
    if failures:
        print()
        for line in failures:
            print("FAIL " + line)
        return 1
    print()
    print("PASS: JCS matches RFC 8785 vectors, legacy digest pinned, divergence reproducible")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
