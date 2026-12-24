"""Receipt emitter skeleton (Phase 0, PROPOSE-ONLY).

Builds receipts following receipts/receipt-schema.v1.json. Phase 1 adds
toolchain pinning, input hashing, and the append-only chain via prior_receipt.
"""

import datetime
import hashlib
import json

SCHEMA = "szl-receipt/v1"
REQUIRED_FIELDS = (
    "schema",
    "kind",
    "contract_id",
    "kernel_version",
    "toolchain",
    "inputs_sha256",
    "fp_mode",
    "backend",
    "result",
    "tolerances",
    "assumptions",
    "prior_receipt",
    "created_at",
)


def make_receipt(kind, contract_id, result, *, toolchain=None, inputs_sha256=None,
                  fp_mode="", backend="", tolerances=None, assumptions=None,
                  prior_receipt=None):
    receipt = {
        "schema": SCHEMA,
        "kind": kind,
        "contract_id": contract_id,
        "kernel_version": 1,
        "toolchain": toolchain or {},
        "inputs_sha256": inputs_sha256 or {},
        "fp_mode": fp_mode,
        "backend": backend,
        "result": result,
        "tolerances": tolerances if tolerances is not None else {},
        "assumptions": assumptions if assumptions is not None else [],
        "prior_receipt": prior_receipt,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    missing = [f for f in REQUIRED_FIELDS if f not in receipt]
    if missing:
        raise ValueError("receipt missing required fields: " + ", ".join(missing))
    return receipt


def receipt_sha256(receipt):
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def receipt_sha256_jcs(receipt):
    """RFC 8785 digest of a receipt.

    Additive on purpose. `receipt_sha256` above is the legacy function and stays
    authoritative for every receipt already written, because their prior_receipt
    links were built with it. New receipts should record this digest instead, so
    that a Rust or Lean verifier computes the same value.

    The two digests differ for any receipt carrying an integral float, an
    exponent below 1e-6, a negative zero, or a non-ASCII string. See
    docs/audit/canonicalisation-divergence-20261223.md.
    """
    try:
        from .canonical_jcs import sha256_of
    except ImportError:  # imported as a top-level module
        from canonical_jcs import sha256_of
    return sha256_of(receipt)
