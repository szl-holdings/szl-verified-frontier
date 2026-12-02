"""Rung C PR#4: Lean/runtime linkage KATs (per the LAP-C7 Kimi design ruling).

Scope (a): exact-mHz predicate mirror of the PINNED Lean spec text
(lean/SzlVerifiedFrontier/Basic.lean, read-only), the certify_band
hypothesis-checking wrapper, and blockKV szl.blockkv.state/v1 linkage with
the cache OFF. NO claim is made or tested here that Python execution proves
or re-proves the Lean theorem band_roundtrip; the KATs EXECUTE the mirror
predicates and witness that the runtime face agrees with the pinned spec
text on example, edge, and adversarial vectors. No cache hit, memoization,
speedup, or performance claim is tested or made (that is PR#5+ scope at the
earliest). The canonical form and every schema are used AS LANDED.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAN_SPEC = ROOT / "lean" / "SzlVerifiedFrontier" / "Basic.lean"

sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tests"))

from szl_verified_frontier import blockkv_cache as B   # landed rung3
from szl_verified_frontier import emit_receipt as E    # landed rung1/2
from szl_verified_frontier import lean_linkage as L    # this PR

DF = 5000
TOL = DF // 2  # 2500, the Lean example tolerance


def make_cert_receipt(measured, nominal, df, err, **kw):
    return L.certification_receipt(measured, nominal, df, err, **kw)


class TestLeanSpecPin(unittest.TestCase):
    """The mirror must track the pinned Lean spec TEXT; drift is caught here."""

    def test_lean_spec_pins_band_constants(self):
        text = LEAN_SPEC.read_text(encoding="utf-8")
        self.assertIn("def bandLo : Int := 690000", text)
        self.assertIn("def bandHi : Int := 2000000", text)
        self.assertIn("def tol (df : Int) : Int := df / 2", text)
        self.assertEqual(L.BAND_LO_MHZ, 690000)
        self.assertEqual(L.BAND_HI_MHZ, 2000000)

    def test_lean_spec_pins_example_vectors(self):
        text = LEAN_SPEC.read_text(encoding="utf-8")
        self.assertIn("inBandTol 690000 5000", text)
        self.assertIn("inBandTol 2000000 5000", text)

    def test_mirror_constants_match_lean_pins(self):
        self.assertEqual(L.BAND_LO_MHZ, L.BAND_LO_MHZ)
        self.assertEqual(L.in_band_tol(690000, DF), True)
        self.assertEqual(L.in_band_tol(2000000, DF), True)


class TestMirrorPredicates(unittest.TestCase):
    """KAT (1): predicate mirror on the Lean example vectors, incl. odd df."""

    def test_within_abs_i_basics(self):
        self.assertTrue(L.within_abs_i(0, 0, 0))
        self.assertTrue(L.within_abs_i(745000, 745250, 250))
        self.assertFalse(L.within_abs_i(745000, 745251, 250))
        self.assertFalse(L.within_abs_i(690000 - TOL - 1, 690000, TOL))

    def test_tol_mhz_even_odd_and_zero(self):
        self.assertEqual(L.tol_mhz(DF), 2500)
        # Lean Int division of a non-negative odd df agrees with floor div.
        self.assertEqual(L.tol_mhz(DF + 1), 2500)
        self.assertEqual(L.tol_mhz(0), 0)

    def test_in_band_edges(self):
        self.assertTrue(L.in_band(L.BAND_LO_MHZ))
        self.assertTrue(L.in_band(L.BAND_HI_MHZ))
        self.assertFalse(L.in_band(L.BAND_LO_MHZ - 1))
        self.assertFalse(L.in_band(L.BAND_HI_MHZ + 1))

    def test_in_band_tol_edge_tolerance(self):
        self.assertTrue(L.in_band_tol(L.BAND_LO_MHZ - TOL, DF))
        self.assertTrue(L.in_band_tol(L.BAND_HI_MHZ + TOL, DF))
        self.assertFalse(L.in_band_tol(L.BAND_LO_MHZ - TOL - 1, DF))
        self.assertFalse(L.in_band_tol(L.BAND_HI_MHZ + TOL + 1, DF))
        self.assertTrue(L.in_band_tol(L.BAND_LO_MHZ, DF))
        self.assertTrue(L.in_band_tol(L.BAND_HI_MHZ, DF))


class TestCertifyBand(unittest.TestCase):
    """KAT (2): certify_band accepts iff every hypothesis holds and the
    returned conclusion equals in_band_tol on the measured vector."""

    def test_accept_example_vectors(self):
        self.assertTrue(L.certify_band(690000, 690000, DF, TOL))
        self.assertTrue(L.certify_band(2000000, 2000000, DF, TOL))

    def test_conclusion_equals_in_band_tol(self):
        for measured, nominal in [(690000, 690000), (2000000, 2000000),
                                  (690000 - TOL, 690000),
                                  (2000000 + TOL, 2000000),
                                  (1345000, 1345000)]:
            with self.subTest(measured=measured, nominal=nominal):
                self.assertTrue(L.certify_band(measured, nominal, DF, TOL))
                self.assertEqual(L.certify_band(measured, nominal, DF, TOL),
                                 L.in_band_tol(measured, DF))

    def test_hypothesis_order_negative_df(self):
        with self.assertRaises(ValueError) as cm:
            L.certify_band(690000, 690000, -1, 0)
        self.assertEqual(str(cm.exception), "hypothesis 0 <= df failed")

    def test_hypothesis_within_abs_fail(self):
        with self.assertRaises(ValueError) as cm:
            L.certify_band(690000 - TOL - 1, 690000, DF, TOL)
        self.assertIn("WithinAbsI", str(cm.exception))

    def test_hypothesis_err_over_tol_fail(self):
        with self.assertRaises(ValueError) as cm:
            L.certify_band(690000 + TOL + 1, 690000, DF, TOL + 1)
        self.assertEqual(str(cm.exception), "hypothesis err <= tol df failed")

    def test_hypothesis_nominal_out_of_band(self):
        with self.assertRaises(ValueError) as cm:
            L.certify_band(690000, 690000 - 1, DF, TOL)
        self.assertEqual(str(cm.exception), "hypothesis inBand nominal failed")


class TestEdgeVectors(unittest.TestCase):
    """KAT (3): band-edge vectors accept, 1 mHz outside reject, df=0 accept,
    negative df rejected."""

    def test_band_edge_accepts(self):
        self.assertTrue(L.certify_band(L.BAND_LO_MHZ - TOL, L.BAND_LO_MHZ, DF, TOL))
        self.assertTrue(L.certify_band(L.BAND_HI_MHZ + TOL, L.BAND_HI_MHZ, DF, TOL))

    def test_one_mhz_outside_rejects(self):
        # 1 mHz beyond the edge tolerance: the WithinAbsI hypothesis fails,
        # exactly as the Lean theorem's contrapositive demands (no vector
        # passes the hypotheses but misses the edge-tolerant conclusion).
        with self.assertRaises(ValueError):
            L.certify_band(L.BAND_LO_MHZ - TOL - 1, L.BAND_LO_MHZ, DF, TOL)
        with self.assertRaises(ValueError):
            L.certify_band(L.BAND_HI_MHZ + TOL + 1, L.BAND_HI_MHZ, DF, TOL)

    def test_nominal_at_band_edges(self):
        self.assertTrue(L.certify_band(690000, 690000, 0, 0))
        self.assertTrue(L.certify_band(2000000, 2000000, 0, 0))

    def test_df_zero_accepts_with_zero_tolerance(self):
        self.assertEqual(L.tol_mhz(0), 0)
        self.assertTrue(L.certify_band(1345000, 1345000, 0, 0))
        with self.assertRaises(ValueError):
            L.certify_band(1345001, 1345000, 0, 0)

    def test_negative_df_rejected(self):
        with self.assertRaises(ValueError):
            L.certify_band(1345000, 1345000, -DF, 0)


class TestAdversarial(unittest.TestCase):
    """KAT (4): adversarial vectors are rejected fail-closed."""

    def test_err_over_tol_rejected(self):
        with self.assertRaises(ValueError):
            L.certify_band(690000 + TOL + 1, 690000, DF, TOL + 1)

    def test_nominal_out_of_band_rejected(self):
        with self.assertRaises(ValueError):
            L.certify_band(690000, 690000 - 1, DF, TOL)
        with self.assertRaises(ValueError):
            L.certify_band(2000000 + 1, 2000000 + 1, DF, TOL)

    def test_float_inputs_rejected_by_type_gate(self):
        for fn, args in [(L.within_abs_i, (690000.0, 690000, 0)),
                         (L.tol_mhz, (5000.0,)),
                         (L.in_band, (690000.0,)),
                         (L.in_band_tol, (690000.0, DF)),
                         (L.certify_band, (690000.0, 690000, DF, TOL))]:
            with self.subTest(fn=fn.__name__):
                with self.assertRaises(TypeError):
                    fn(*args)

    def test_bool_inputs_rejected_by_type_gate(self):
        with self.assertRaises(TypeError):
            L.certify_band(True, 690000, DF, TOL)
        with self.assertRaises(TypeError):
            L.certify_band(690000, 690000, DF, True)

    def test_negative_err_rejected(self):
        # measured == nominal with err < 0 fails WithinAbsI: -t <= 0 <= t is
        # false for negative t, so the hypothesis check is fail-closed.
        with self.assertRaises(ValueError) as cm:
            L.certify_band(690000, 690000, DF, -1)
        self.assertIn("WithinAbsI", str(cm.exception))


class TestBlockKVLinkage(unittest.TestCase):
    """KAT (5): blockKV linkage round-trip with the cache OFF: (digest,
    entry_id) keying, identical re-put no-op, differing entry_id with the
    same digest = distinct entry."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cache = B.BlockKVCache(enabled=False, store_dir=self._tmp.name)

    def test_receipt_shape(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        self.assertEqual(r["kind"], "band_certification")
        self.assertEqual(r["contract_id"], "coffee_tmm_1d:v1")
        self.assertEqual(r["fp_mode"], "exact-integer-mHz")
        self.assertEqual(r["toolchain"]["lean_spec_pin"], L.LEAN_TOOLCHAIN_PIN)
        self.assertEqual(r["tolerances"]["edge_tolerance_mhz"], TOL)
        self.assertTrue(r["assumptions"])
        self.assertIsNone(r["prior_receipt"])
        self.assertEqual(r["result"]["certified"], True)
        # landed emitter canonical digest is well-formed
        self.assertEqual(len(L.grounding_digest(r)), 64)

    def test_certification_receipt_fail_closed(self):
        # an uncertifiable vector never produces a receipt
        with self.assertRaises(ValueError):
            make_cert_receipt(690000, 690000 - 1, DF, TOL)

    def test_prior_receipt_linkage(self):
        first = make_cert_receipt(690000, 690000, DF, TOL)
        second = make_cert_receipt(2000000, 2000000, DF, TOL,
                                   prior_receipt=L.grounding_digest(first))
        self.assertEqual(second["prior_receipt"], L.grounding_digest(first))

    def test_entry_validates_with_landed_validator(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        entry = L.blockkv_entry_from_receipt(r)
        digest = B.validate_entry(entry)  # raises on any defect
        self.assertEqual(digest, entry["artifact_sha256"])
        self.assertEqual(entry["schema"], B.SCHEMA)
        self.assertEqual(entry["contract"], "coffee_tmm_1d:v1")
        self.assertEqual(entry["grounding_receipts"], [L.grounding_digest(r)])
        self.assertEqual(entry["payload_sha256"], L.grounding_digest(r))

    def test_put_get_round_trip_cache_off(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        entry = L.blockkv_entry_from_receipt(r)
        self.assertFalse(self.cache.enabled)  # cache-OFF is the default
        digest = self.cache.put(entry, "coffee-band-cert-a")
        self.assertEqual(digest, entry["artifact_sha256"])
        served = self.cache.get(digest, "coffee-band-cert-a")
        self.assertEqual(json.dumps(served, sort_keys=True),
                         json.dumps(entry, sort_keys=True))

    def test_identical_reput_is_noop(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        entry = L.blockkv_entry_from_receipt(r)
        d1 = self.cache.put(entry, "coffee-band-cert-a")
        d2 = self.cache.put(entry, "coffee-band-cert-a")
        self.assertEqual(d1, d2)
        self.assertEqual(self.cache.records_for_digest(d1),
                         ["coffee-band-cert-a"])
        served = self.cache.get(d1, "coffee-band-cert-a")
        self.assertEqual(json.dumps(served, sort_keys=True),
                         json.dumps(entry, sort_keys=True))

    def test_distinct_entry_ids_same_digest_distinct_entries(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        entry = L.blockkv_entry_from_receipt(r)
        d1 = self.cache.put(entry, "cert-link-1")
        d2 = self.cache.put(entry, "cert-link-2")
        self.assertEqual(d1, d2)
        self.assertEqual(self.cache.records_for_digest(d1),
                         ["cert-link-1", "cert-link-2"])
        self.assertIsNot(self.cache.get(d1, "cert-link-1"), None)
        self.assertIsNot(self.cache.get(d1, "cert-link-2"), None)


class TestTamperedGroundingNegative(unittest.TestCase):
    """KAT (6): tampered grounding receipts fail landed validation."""

    def _entry(self):
        r = make_cert_receipt(690000, 690000, DF, TOL)
        return L.blockkv_entry_from_receipt(r)

    def test_tampered_grounding_digest_rejected(self):
        entry = self._entry()
        entry["grounding_receipts"] = ["0" * 64]
        with self.assertRaises(B.BlockKVError):
            B.validate_entry(entry)

    def test_tampered_payload_identity_rejected(self):
        entry = self._entry()
        entry["payload_sha256"] = L.grounding_digest(
            make_cert_receipt(2000000, 2000000, DF, TOL))
        with self.assertRaises(B.BlockKVError):
            B.validate_entry(entry)

    def test_tampered_entry_rejected_by_put_fail_closed(self):
        entry = self._entry()
        entry["grounding_receipts"] = ["0" * 64]
        with tempfile.TemporaryDirectory() as tmp:
            cache = B.BlockKVCache(enabled=False, store_dir=tmp)
            with self.assertRaises(B.BlockKVError):
                cache.put(entry, "tampered")
            self.assertEqual(cache.records_for_digest(B.canonical_digest(entry)), [])


if __name__ == "__main__":
    unittest.main()
