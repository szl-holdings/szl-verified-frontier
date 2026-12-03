"""Rung C item-5: integration validation KATs (close-out, per the Kimi item-5 design ruling).

Tests-of-tests confirming the LANDED rung C chain is wired and green as an
integrated whole, with the cache OFF everywhere: receipt harness (emit_receipt)
-> certification via the exact-mHz Lean mirror (lean_linkage.certify_band /
certification_receipt, prior_receipt chaining) -> blockKV szl.blockkv.state/v1
entry construction and validation (blockkv_cache as-is, cache-off) -> put/get
round-trip and fail-closed tamper rejection. No new runtime functionality is
added or claimed. No performance claim is made or tested. Cache-on activation
is OWNER-GATED and appears nowhere in the production sources (asserted below).
The Lean plane stays a pinned read-only text artifact; nothing here proves,
re-proves, or machine-checks any Lean theorem.
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAN_SPEC = ROOT / "lean" / "SzlVerifiedFrontier" / "Basic.lean"
PKG = ROOT / "python" / "szl_verified_frontier"

sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tests"))

from szl_verified_frontier import blockkv_cache as B   # landed rung3
from szl_verified_frontier import emit_receipt as E    # landed rung1/2
from szl_verified_frontier import lean_linkage as L    # landed rung4

DF = 5000
TOL = DF // 2


class TestLandedChainWired(unittest.TestCase):
    """The four landed production modules import and agree on the shared pins."""

    def test_production_modules_import(self):
        import szl_verified_frontier  # package init
        self.assertTrue(hasattr(E, "make_receipt"))
        self.assertTrue(hasattr(E, "receipt_sha256"))
        self.assertTrue(hasattr(B, "BlockKVCache"))
        self.assertTrue(hasattr(B, "validate_entry"))
        self.assertTrue(hasattr(L, "certify_band"))
        self.assertTrue(hasattr(L, "certification_receipt"))
        self.assertTrue(hasattr(L, "blockkv_entry_from_receipt"))

    def test_shared_pins_agree_with_lean_text(self):
        text = LEAN_SPEC.read_text(encoding="utf-8")
        self.assertIn("def bandLo : Int := 690000", text)
        self.assertIn("def bandHi : Int := 2000000", text)
        self.assertEqual(L.BAND_LO_MHZ, 690000)
        self.assertEqual(L.BAND_HI_MHZ, 2000000)
        self.assertEqual(L.CONTRACT_ID, "coffee_tmm_1d:v1")
        self.assertEqual(B.SCHEMA, "szl.blockkv.state/v1")
        self.assertEqual(E.SCHEMA, "szl-receipt/v1")

    def test_cache_default_is_off_everywhere(self):
        # default constructor and every use in this suite stay cache-off
        self.assertFalse(B.BlockKVCache().enabled)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(B.BlockKVCache(store_dir=tmp).enabled)
        # no production source activates the cache (owner-gated, forbidden);
        # regex-hardened per the Kimi diff adjudication q2(1) so whitespace,
        # attribute assignment, and formatting variants cannot bypass the scan
        pat = re.compile(r"enabled\s*=\s*True")
        attr_pat = re.compile(r"\.enabled\s*=\s*True")
        for src in sorted(PKG.glob("*.py")):
            body = src.read_text(encoding="utf-8")
            self.assertIsNone(pat.search(body), src.name)
            self.assertIsNone(attr_pat.search(body), src.name)


class TestEndToEndChain(unittest.TestCase):
    """Full landed chain end-to-end, cache-off: certify -> receipt -> entry
    -> validate -> put/get -> tamper rejection."""

    def _tmp_cache(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return B.BlockKVCache(enabled=False, store_dir=tmp.name)

    def test_full_chain_known_answer(self):
        # 1. certify + receipt via the landed emitter
        r1 = L.certification_receipt(690000, 690000, DF, TOL)
        self.assertEqual(r1["kind"], "band_certification")
        self.assertEqual(r1["contract_id"], "coffee_tmm_1d:v1")
        self.assertEqual(r1["result"]["certified"], True)
        self.assertEqual(r1["fp_mode"], "exact-integer-mHz")
        d1 = L.grounding_digest(r1)
        self.assertEqual(d1, E.receipt_sha256(r1))  # landed emitter canonical path
        # 2. chain a second certificate through prior_receipt
        r2 = L.certification_receipt(2000000, 2000000, DF, TOL,
                                     prior_receipt=d1)
        self.assertEqual(r2["prior_receipt"], d1)
        d2 = L.grounding_digest(r2)
        self.assertNotEqual(d2, d1)
        # 3. blockKV entry construction + landed validation
        entry = L.blockkv_entry_from_receipt(r2)
        digest = B.validate_entry(entry)  # raises on any defect
        self.assertEqual(digest, entry["artifact_sha256"])
        self.assertEqual(entry["grounding_receipts"], [d2])
        self.assertEqual(entry["payload_sha256"], d2)
        # 4. cache-off put/get round-trip is byte-identical
        cache = self._tmp_cache()
        self.assertFalse(cache.enabled)
        stored = cache.put(entry, "rung5-integration-a")
        self.assertEqual(stored, digest)
        served = cache.get(digest, "rung5-integration-a")
        self.assertEqual(json.dumps(served, sort_keys=True),
                         json.dumps(entry, sort_keys=True))
        # 5. re-put is a no-op; identity is the (digest, entry_id) pair
        self.assertEqual(cache.put(entry, "rung5-integration-a"), digest)
        self.assertEqual(cache.records_for_digest(digest),
                         ["rung5-integration-a"])

    def test_chain_conclusion_grid(self):
        # certify_band conclusion equals in_band_tol across a measured grid,
        # and every accepted certificate lands certified=True
        for nominal in (L.BAND_LO_MHZ, 1345000, L.BAND_HI_MHZ):
            for df in (0, DF):
                tol = df // 2
                # measured stays within the hypotheses: |measured - nominal| <= tol
                for measured in (nominal, nominal - tol, nominal + tol):
                    with self.subTest(nominal=nominal, df=df, measured=measured):
                        self.assertTrue(L.certify_band(measured, nominal, df, tol))
                        r = L.certification_receipt(measured, nominal, df, tol)
                        self.assertEqual(r["result"]["certified"], True)

    def test_chain_fail_closed_at_the_front(self):
        # an uncertifiable vector produces no receipt, hence no entry
        with self.assertRaises(ValueError):
            L.certification_receipt(690000, 690000 - 1, DF, TOL)
        with self.assertRaises(ValueError):
            L.certification_receipt(690000 - TOL - 1, 690000, DF, TOL)

    def test_chain_tamper_rejection_end_to_end(self):
        r = L.certification_receipt(690000, 690000, DF, TOL)
        entry = L.blockkv_entry_from_receipt(r)
        entry["grounding_receipts"] = ["0" * 64]
        with self.assertRaises(B.BlockKVError):
            B.validate_entry(entry)
        cache = self._tmp_cache()
        with self.assertRaises(B.BlockKVError):
            cache.put(entry, "rung5-tamper")
        # fail-closed: no partial state was stored
        self.assertEqual(cache.records_for_digest(B.canonical_digest(entry)), [])


class TestCloseoutAttestations(unittest.TestCase):
    """Written attestations of the close-out record, witnessed by tests."""

    def test_forbidden_claims_not_in_authored_surface(self):
        # the close-out surface makes no theorem-proof, machine-check, or
        # performance claim; the honesty block stays in the linkage module
        body = (PKG / "lean_linkage.py").read_text(encoding="utf-8")
        # pin the honesty block wording itself (disclaimers, not claims)
        self.assertIn("does NOT prove, re-prove, or machine-check", body)
        self.assertIn("No cache hit / memoization / speedup / performance "
                      "claim is made or implied", body)
        self.assertIn("NOT physical measurement evidence", body)
        self.assertIn("HONESTY", body)

    def test_manifest_and_closeout_doc_present(self):
        mani = ROOT / "audit" / "c" / "rung5-manifest.json"
        doc = ROOT / "audit" / "c" / "rung5-closeout.md"
        self.assertTrue(mani.exists())
        self.assertTrue(doc.exists())
        m = json.loads(mani.read_text(encoding="utf-8"))
        self.assertEqual(m["schema"], "szl.c.rung5-manifest/v1")
        self.assertEqual(m["step"], 5)
        self.assertEqual(m["cache_on"], "owner-gated; not executed; not authorized by any standing directive")
        text = doc.read_text(encoding="utf-8")
        self.assertIn("a382d237c9e43503fb75729f5a2ce730f542a521", text)
        self.assertIn("owner-gated", text)


if __name__ == "__main__":
    unittest.main()
