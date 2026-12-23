"""Tests for quartet_receipts (producer side). Fail-closed: any unexpected error fails the run.
Run: python -m unittest scripts.test_quartet_receipts -v   (or python scripts/test_quartet_receipts.py)
"""
import base64
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from quartet_receipts.canonical import canonical_bytes, signed_message
from quartet_receipts.receipt import build, validate_semantics, derive_status
from quartet_receipts.signing import (generate_keypair, sign_receipt, verify_signature,
                                      make_registry_entry, key_id_for_private)


def registry_for(key_id, priv, revoked=False, valid_from="2026-01-01T00:00:00Z",
                 valid_to="2099-01-01T00:00:00Z"):
    from cryptography.hazmat.primitives import serialization
    pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    entry = make_registry_entry(key_id, base64.b64encode(pem).decode("ascii"),
                                valid_from, valid_to)
    entry["revoked"] = revoked
    return {"keys": [entry]}


def sample_receipt(**over):
    actor = {"kind": "agent", "id": "cto-seat", "version": "lap267"}
    delegation = {"granted_by": "stephenlutar2-hash", "scope": "propose-only",
                  "issued_at": "2026-12-22T00:00:00Z", "expires_at": "2026-12-23T00:00:00Z"}
    authorization = {"policy_sha256": "3c162cdde461c58bdb77085e56018821df57eedb85f527b79c4b2cdf5207c6a8",
                    "decision": "ALLOW", "reason": "owner directive 2026-12-22, propose-only scope"}
    source = {"repo": "szl-holdings/szl-verified-frontier",
              "commit": "0e239cc7f2292fed116c63c0b2749b1cf9e7c790", "dirty": False}
    inputs = [{"uri": "in://quartet/graph.json",
               "sha256": "d95a9efb3321b7a4dc86d34c4da76d13464f1687bcbf6488fe62065a89470d18",
               "bytes": 3207, "license": "Apache-2.0"}]
    environment = {"os": "linux", "python": "3.12", "cuda": None, "gpu": None, "kernel": "6.8.0"}
    stages = [{"name": "cpu-replay", "started_at": "2026-12-22T03:00:00Z",
               "ended_at": "2026-12-22T03:01:00Z", "status": "PASS",
               "output_sha256": "aa" * 32}]
    r = build(actor, delegation, authorization, source, inputs, environment, stages,
              parity={"semantic": "PASS", "numeric_tolerance": 0.0})
    for k, v in over.items():
        r[k] = v
    return r


class TestCanonical(unittest.TestCase):
    def test_byte_exact_vectors(self):
        # NORMATIVE vectors: any conforming implementation must match byte-for-byte.
        v1 = {"b": 1, "a": "x"}
        self.assertEqual(canonical_bytes(v1), b'{"a":"x","b":1}')
        v2 = {"k": "caf" + chr(233)}  # real codepoint U+00E9
        expected = b'{"k":"caf' + bytes([92]) + b'u00e9"}'
        self.assertEqual(canonical_bytes(v2), expected)
        v3 = {"z": [1, 2], "y": {"n": None}}
        self.assertEqual(canonical_bytes(v3), b'{"y":{"n":null},"z":[1,2]}')

    def test_signed_message_retains_key_id(self):
        r = sample_receipt()
        r["signature"] = {"algorithm": "Ed25519", "key_id": "ab" * 32, "value": "zz"}
        msg = signed_message(r)
        self.assertIn(b'"key_id"', msg)
        self.assertNotIn(b"zz", msg)  # signature value itself is NOT signed
        self.assertTrue(msg.startswith(b"szl.quartet.receipt.v1\x00"))


class TestSignVerify(unittest.TestCase):
    def test_roundtrip_valid(self):
        priv, kid = generate_keypair()
        r = sample_receipt()
        signed = sign_receipt(r, priv, kid)
        ok, reason = verify_signature(signed, registry_for(kid, priv), at_time="2026-12-22T06:00:00Z")
        self.assertTrue(ok, reason)

    def test_tampered_field_rejected(self):
        priv, kid = generate_keypair()
        signed = sign_receipt(sample_receipt(), priv, kid)
        signed["metrics"]["injected"] = 1.0
        ok, reason = verify_signature(signed, registry_for(kid, priv), at_time="2026-12-22T06:00:00Z")
        self.assertFalse(ok)
        self.assertEqual(reason, "SIGNATURE_INVALID")

    def test_key_id_tamper_rejected(self):
        priv, kid = generate_keypair()
        signed = sign_receipt(sample_receipt(), priv, kid)
        signed["signature"]["key_id"] = "cd" * 32
        ok, reason = verify_signature(signed, registry_for(kid, priv), at_time="2026-12-22T06:00:00Z")
        self.assertFalse(ok)

    def test_revoked_key(self):
        priv, kid = generate_keypair()
        signed = sign_receipt(sample_receipt(), priv, kid)
        ok, reason = verify_signature(signed, registry_for(kid, priv, revoked=True),
                                      at_time="2026-12-22T06:00:00Z")
        self.assertFalse(ok)
        self.assertEqual(reason, "KEY_REVOKED")

    def test_expired_key(self):
        priv, kid = generate_keypair()
        signed = sign_receipt(sample_receipt(), priv, kid)
        ok, reason = verify_signature(signed, registry_for(kid, priv),
                                      at_time="2100-01-01T00:00:00Z")
        self.assertFalse(ok)
        self.assertEqual(reason, "KEY_EXPIRED")

    def test_unknown_key(self):
        priv, kid = generate_keypair()
        other, _ = generate_keypair()
        signed = sign_receipt(sample_receipt(), priv, kid)
        ok, reason = verify_signature(signed, registry_for(kid, other), at_time="2026-12-22T06:00:00Z")
        self.assertIn(reason, ("KEY_NOT_IN_REGISTRY", "KEY_ID_MISMATCH"))


class TestSemantics(unittest.TestCase):
    def test_dirty_source_blocks_pass(self):
        r = sample_receipt(source={"repo": "szl-holdings/szl-verified-frontier",
                                   "commit": "0e239cc7f2292fed116c63c0b2749b1cf9e7c790", "dirty": True})
        ok, reasons = validate_semantics(r)
        self.assertFalse(ok)
        self.assertIn("SOURCE_DIRTY", reasons)
        status, why = derive_status(r)
        self.assertEqual(status, "HOLD")

    def test_unknown_license_blocks_pass(self):
        r = sample_receipt(inputs=[{"uri": "in://x", "sha256": "aa" * 32, "bytes": 1, "license": "UNKNOWN"}])
        status, why = derive_status(r)
        self.assertEqual(status, "HOLD")
        self.assertTrue(any(x.startswith("INPUT_LICENSE_UNKNOWN") for x in why))

    def test_not_run_stage_never_passes(self):
        r = sample_receipt(stages=[{"name": "replay", "started_at": None, "ended_at": None,
                                    "status": "NOT_RUN", "output_sha256": None}])
        status, why = derive_status(r)
        self.assertEqual(status, "HOLD")
        self.assertIn("STAGE_NOT_PASS:replay", why)

    def test_not_run_with_output_is_contradiction(self):
        r = sample_receipt(stages=[{"name": "replay", "started_at": None, "ended_at": None,
                                    "status": "NOT_RUN", "output_sha256": "aa" * 32}])
        ok, reasons = validate_semantics(r)
        self.assertIn("NOT_RUN_WITH_OUTPUT:replay", reasons)

    def test_unknown_parity_never_pass(self):
        r = sample_receipt(parity={"semantic": "UNKNOWN", "numeric_tolerance": 0.0})
        status, why = derive_status(r)
        self.assertEqual(status, "HOLD")

    def test_vacuous_and_unbound_stages_hold(self):
        base = sample_receipt()["stages"][0]
        cases = [
            ([], "NO_STAGE_EVIDENCE"),
            ([dict(base, output_sha256=None)], "PASS_STAGE_WITHOUT_OUTPUT_HASH:cpu-replay"),
            ([dict(base, started_at=None)], "PASS_STAGE_TIME_INVALID:cpu-replay"),
            ([dict(base, ended_at="2026-12-22T02:00:00Z")], "PASS_STAGE_TIME_REVERSED:cpu-replay"),
            ([base, dict(base)], "STAGE_NAME_INVALID_OR_DUPLICATE"),
        ]
        for stages, expected in cases:
            with self.subTest(expected=expected):
                status, why = derive_status(sample_receipt(stages=stages))
                self.assertEqual(status, "HOLD")
                self.assertIn(expected, why)

    def test_full_pass_derivation(self):
        status, why = derive_status(sample_receipt())
        self.assertEqual(status, "PASS")
        self.assertEqual(why, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
