#!/usr/bin/env python3
"""pass@k harness tests, including the tool differential (repo rule:
no new verification tool without a differential test of the tool).

The closed-form estimator is differentially tested against exhaustive
subset enumeration for small n, exactness is tested at large n, and the
receipt chain is exercised against the repo receipt conventions.
"""

import json
import os
import sys
import tempfile
import unittest
from fractions import Fraction
from itertools import product
from math import comb

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from passatk.harness import (brute_force_pass_at_k, build_receipt, evaluate,
                             load_results, pass_at_k, run_self_differential)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class EstimatorTests(unittest.TestCase):
    def test_known_values(self):
        # n=8, c=4, k=1: pass@1 = c/n = 1/2
        self.assertEqual(pass_at_k(8, 4, 1), Fraction(1, 2))
        # n=8, c=4, k=4: 1 - C(4,4)/C(8,4) = 1 - 1/70 = 69/70
        self.assertEqual(pass_at_k(8, 4, 4), Fraction(69, 70))
        # n=10, c=1, k=10 -> all samples drawn, must include the passer
        self.assertEqual(pass_at_k(10, 1, 10), Fraction(1))
        # n=10, c=0, k=10 -> all samples drawn, all fail
        self.assertEqual(pass_at_k(10, 0, 10), Fraction(0))

    def test_edges(self):
        for n in range(1, 12):
            self.assertEqual(pass_at_k(n, 0, 1), Fraction(0))
            for k in range(1, n + 1):
                self.assertEqual(pass_at_k(n, 0, k), Fraction(0))
                self.assertEqual(pass_at_k(n, n, k), Fraction(1))
            # k = n: 1 iff at least one passer
            self.assertEqual(pass_at_k(n, 0, n), Fraction(0))
            self.assertEqual(pass_at_k(n, 1, n), Fraction(1))

    def test_single_sample(self):
        self.assertEqual(pass_at_k(1, 1, 1), Fraction(1))
        self.assertEqual(pass_at_k(1, 0, 1), Fraction(0))
        with self.assertRaises(ValueError):
            pass_at_k(1, 1, 2)

    def test_rejects_invalid(self):
        for bad in [(5, 2, 6), (5, 2, 0), (5, 2, -1), (0, 0, 1),
                    (5, 6, 1), (5, -1, 1)]:
            with self.assertRaises(ValueError):
                pass_at_k(*bad)

    def test_no_float_in_estimator(self):
        v = pass_at_k(100, 37, 10)
        self.assertIsInstance(v, Fraction)

    def test_large_n_exactness(self):
        # exact integer ratio at n=200, no float can represent this
        n, c, k = 200, 137, 50
        expected = Fraction(1) - Fraction(comb(n - c, k), comb(n, k))
        self.assertEqual(pass_at_k(n, c, k), expected)
        self.assertEqual(pass_at_k(n, 0, k), Fraction(0))
        self.assertEqual(pass_at_k(n, n, k), Fraction(1))


class ToolDifferentialTests(unittest.TestCase):
    """Repo rule: differential test of the verification tool itself.

    Closed form vs exhaustive subset enumeration for every c for small n.
    """

    def test_closed_form_matches_enumeration(self):
        for n in range(1, 9):
            for c in range(0, n + 1):
                samples = [i < c for i in range(n)]
                for k in range(1, n + 1):
                    self.assertEqual(
                        pass_at_k(n, c, k),
                        brute_force_pass_at_k(samples, k),
                        msg="n=%d c=%d k=%d" % (n, c, k),
                    )

    def test_enumeration_is_order_independent(self):
        for perm in product((True, False), repeat=4):
            for k in (1, 2, 3, 4):
                self.assertEqual(
                    brute_force_pass_at_k(list(perm), k),
                    brute_force_pass_at_k(list(reversed(perm)), k),
                )

    def test_self_differential_witness(self):
        w = run_self_differential(5)
        self.assertTrue(w["all_equal"])
        self.assertEqual(w["max_n"], 5)
        self.assertGreater(w["comparisons"], 0)
        self.assertGreater(w["subsets_enumerated"], 0)


class HarnessTests(unittest.TestCase):
    DEMO = os.path.join(ROOT, "examples", "passatk-demo.json")

    def test_load_and_evaluate_demo(self):
        results = load_results(self.DEMO)
        ev = evaluate(results, [1, 5, 10])
        by_id = {t["id"]: t for t in ev["targets"]}
        # dot_f64_fixed40: 40 samples, 40 correct -> pass@k = 1 everywhere
        d = by_id["dot_f64_fixed40"]
        self.assertEqual((d["n"], d["c"]), (40, 40))
        self.assertEqual(Fraction(*d["pass_at_k"]["5"]["exact"]), Fraction(1))
        # tmm_band_grid: 361 samples, 358 correct
        t = by_id["tmm_band_grid"]
        self.assertEqual((t["n"], t["c"]), (361, 358))
        self.assertEqual(
            Fraction(*t["pass_at_k"]["1"]["exact"]), Fraction(358, 361))
        # lean_band_roundtrip: 12 samples, 12 correct
        lb = by_id["lean_band_roundtrip"]
        self.assertEqual((lb["n"], lb["c"]), (12, 12))
        # short target must report UNAVAILABLE, never imputed
        short = by_id["short_n8_c6"]
        self.assertEqual(short["pass_at_k"]["10"]["status"], "UNAVAILABLE_k_gt_n")
        # aggregate k=1: exact mean over all four targets
        m1 = Fraction(*ev["aggregate"]["1"]["mean_exact"])
        expected = (Fraction(40, 40) + Fraction(358, 361) + Fraction(12, 12)
                    + Fraction(6, 8)) / 4
        self.assertEqual(m1, expected)
        # k=10 aggregate measured only the three targets with n >= 10
        self.assertEqual(ev["aggregate"]["10"]["targets_measured"], 3)
        # k where nothing qualifies: UNAVAILABLE, not fabricated
        ev_all_short = evaluate({"targets": [
            {"id": "tiny", "samples": [True, False]}]}, [5])
        self.assertEqual(ev_all_short["aggregate"]["5"]["status"], "UNAVAILABLE")

    def test_evaluate_rejects_bad_ks(self):
        results = load_results(self.DEMO)
        with self.assertRaises(ValueError):
            evaluate(results, [0])
        with self.assertRaises(ValueError):
            evaluate(results, [-3])

    def test_load_results_validation(self):
        with tempfile.TemporaryDirectory() as td:
            bad = os.path.join(td, "bad.json")
            for payload in (
                {"targets": []},
                {"no_targets": 1},
                {"targets": [{"id": "x", "samples": []}]},
                {"targets": [{"id": "x", "samples": [1, 2]}]},
                {"targets": [{"id": "", "samples": [True]}]},
                {"targets": [{"id": "x", "samples": [True]},
                             {"id": "x", "samples": [True]}]},
            ):
                with open(bad, "w") as f:
                    json.dump(payload, f)
                with self.assertRaises(ValueError):
                    load_results(bad)

    def test_receipt_chain_and_fields(self):
        results = load_results(self.DEMO)
        ev = evaluate(results, [1, 5])
        ev["differential_witness"] = run_self_differential(5)
        receipt = build_receipt(self.DEMO, ev, os.path.join(ROOT, "receipts"))
        for field in ("schema", "kind", "contract_id", "kernel_version",
                      "toolchain", "inputs_sha256", "fp_mode", "backend",
                      "result", "tolerances", "assumptions", "prior_receipt",
                      "created_at"):
            self.assertIn(field, receipt)
        self.assertEqual(receipt["schema"], "szl-receipt/v1")
        self.assertEqual(receipt["kind"], "benchmark")
        self.assertEqual(receipt["contract_id"], "passatk/recipe_profile:v1")
        prior = receipt["prior_receipt"]
        if prior is not None:
            self.assertEqual(len(prior), 64)
            int(prior, 16)  # raises if not hex
        # estimator honesty recorded
        self.assertTrue(any("certifies no physics" in a or
                            "does not re-verify target semantics" in a
                            for a in receipt["assumptions"]))
        self.assertTrue(any("i.i.d." in a for a in receipt["assumptions"]))
        self.assertIn("differential_witness", receipt["result"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
