"""Lean/runtime linkage (rung C PR#4, per the LAP-C7 Kimi design ruling).

Mirrors the PINNED Lean specification text (lean/SzlVerifiedFrontier/Basic.lean,
Phase 1, READ-ONLY: leanprover/lean4:v4.35.0) in exact integer milli-Hertz,
checks the coffee_tmm_1d:v1 band-certification hypotheses at runtime, and links
certified receipts into the landed block-KV cache contract (szl.blockkv.state/v1)
via put() with the cache OFF.

HONESTY (per the design ruling, forbidden claims):
- Executing the predicates does NOT prove, re-prove, or machine-check the Lean
  theorem band_roundtrip; the Lean plane stays a pinned compiled artifact.
- No cache hit / memoization / speedup / performance claim is made or implied.
- The canonical form and every schema stay untouched; this module only
  CONSTRUCTS entries for the landed validator.
- Receipt digests are linkage fixtures, NOT physical measurement evidence.
"""

from __future__ import annotations

import hashlib
import json

from . import blockkv_cache as B
from . import emit_receipt as E

__all__ = [
    "CONTRACT_ID",
    "BAND_LO_MHZ",
    "BAND_HI_MHZ",
    "LEAN_TOOLCHAIN_PIN",
    "within_abs_i",
    "tol_mhz",
    "in_band",
    "in_band_tol",
    "certify_band",
    "certification_receipt",
    "grounding_digest",
    "blockkv_entry_from_receipt",
]

CONTRACT_ID = "coffee_tmm_1d:v1"
BAND_LO_MHZ = 690000      # mirror of Lean bandLo (690 Hz in mHz)
BAND_HI_MHZ = 2000000     # mirror of Lean bandHi (2000 Hz in mHz)
LEAN_TOOLCHAIN_PIN = "leanprover/lean4:v4.35.0 (Phase-1 pinned artifact, read-only)"


def _int_gate(value, name: str) -> int:
    """Exact-integer type gate: bool and non-int inputs are rejected
    fail-closed (the Lean plane is Int-valued; floats have no mirror here)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(name + " must be an exact int (mHz), got " + type(value).__name__)
    return value


def within_abs_i(x: int, r: int, t: int) -> bool:
    """Mirror of Lean WithinAbsI x r t : -t <= x - r <= t."""
    _int_gate(x, "x")
    _int_gate(r, "r")
    _int_gate(t, "t")
    return -t <= x - r <= t


def tol_mhz(df: int) -> int:
    """Mirror of Lean tol df = df / 2 for df >= 0 (Lean Int division on
    non-negatives agrees with Python floor division; certify_band gates
    df >= 0, so the mirror is exact on every reachable input)."""
    _int_gate(df, "df")
    return df // 2


def in_band(f: int) -> bool:
    """Mirror of Lean inBand f : bandLo <= f <= bandHi."""
    _int_gate(f, "f")
    return BAND_LO_MHZ <= f <= BAND_HI_MHZ


def in_band_tol(f: int, df: int) -> bool:
    """Mirror of Lean inBandTol f df : bandLo - tol df <= f <= bandHi + tol df."""
    _int_gate(f, "f")
    return BAND_LO_MHZ - tol_mhz(df) <= f <= BAND_HI_MHZ + tol_mhz(df)


def certify_band(measured_mhz: int, nominal_mhz: int, df_mhz: int,
                 err_mhz: int) -> bool:
    """Runtime face of the Lean theorem band_roundtrip.

    Checks the theorem HYPOTHESES in order and returns the conclusion
    (which the Lean theorem guarantees under those hypotheses; this function
    EXECUTES the predicates, it does not prove anything):
      0 <= df, WithinAbsI measured nominal err, err <= tol df, inBand nominal
    Raises ValueError naming the failed hypothesis; returns True (the
    edge-tolerant conclusion in_band_tol measured df always holds when the
    hypotheses pass, and the caller may assert the computed agreement).
    """
    _int_gate(measured_mhz, "measured_mhz")
    _int_gate(nominal_mhz, "nominal_mhz")
    _int_gate(df_mhz, "df_mhz")
    _int_gate(err_mhz, "err_mhz")
    if df_mhz < 0:
        raise ValueError("hypothesis 0 <= df failed")
    if not within_abs_i(measured_mhz, nominal_mhz, err_mhz):
        raise ValueError("hypothesis WithinAbsI measured nominal err failed")
    if err_mhz > tol_mhz(df_mhz):
        raise ValueError("hypothesis err <= tol df failed")
    if not in_band(nominal_mhz):
        raise ValueError("hypothesis inBand nominal failed")
    return in_band_tol(measured_mhz, df_mhz)


def certification_receipt(measured_mhz: int, nominal_mhz: int, df_mhz: int,
                          err_mhz: int, *, backend: str = "szl-python-runtime",
                          prior_receipt=None) -> dict:
    """Build a szl-receipt/v1 receipt for a certified band result using the
    landed emitter AS-IS (emit_receipt.make_receipt). Certifies first
    (fail-closed: an uncertifiable vector never produces a receipt)."""
    certify_band(measured_mhz, nominal_mhz, df_mhz, err_mhz)
    inputs = {"measured_mhz": measured_mhz, "nominal_mhz": nominal_mhz,
              "df_mhz": df_mhz, "err_mhz": err_mhz}
    payload = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return E.make_receipt(
        kind="band_certification",
        contract_id=CONTRACT_ID,
        result=dict(inputs, certified=True),
        toolchain={"lean_spec_pin": LEAN_TOOLCHAIN_PIN},
        inputs_sha256={"band_vector": hashlib.sha256(payload).hexdigest()},
        fp_mode="exact-integer-mHz",
        backend=backend,
        tolerances={"edge_tolerance_mhz": tol_mhz(df_mhz),
                    "rule": "df/2 edge tolerance (Lean band_roundtrip hypotheses)"},
        assumptions=["exact integer milli-Hertz arithmetic",
                     "Lean specification text read-only (pinned Phase-1 artifact)"],
        prior_receipt=prior_receipt,
    )


def grounding_digest(receipt: dict) -> str:
    """Canonical sha256 of the receipt via the landed emitter path."""
    return E.receipt_sha256(receipt)


def blockkv_entry_from_receipt(receipt: dict) -> dict:
    """Link a certified receipt into the block-KV contract: a
    szl.blockkv.state/v1 entry whose canonical fields carry the contract,
    kernel version, fp mode, platform, the receipt digest as payload
    identity, and the receipt digest as its grounding receipt. Uses the
    landed cache module as-is; the artifact digest is computed with the
    landed canonical form. The cache stays OFF everywhere."""
    grounding = grounding_digest(receipt)
    entry = {
        "schema": B.SCHEMA,
        "contract": receipt["contract_id"],
        "kernel_version": str(receipt["kernel_version"]),
        "fp_mode": receipt["fp_mode"],
        "platform": receipt["backend"] or "szl-python-runtime",
        "payload_sha256": grounding,
        "grounding_receipts": [grounding],
        "created_at": receipt["created_at"],
    }
    entry["artifact_sha256"] = B.canonical_digest(entry)
    return entry
