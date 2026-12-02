#!/usr/bin/env python3
"""Measured pass@k evaluation set tests (rung A: eval-set growth).

The eval set (examples/passatk-evalset-20261202.json) is a measured
artifact: every boolean was produced by a differential run (8000 dot_f64
targets x 50 samples, bit-exact; 2000 tmm targets x 200 frequency samples,
abs deviation <= 1e-12). The measurement receipt records per-target
(n, c, mismatches); the harness receipt chains to it via sha256.

These tests pin the set to its receipts so silent regeneration or drift
fails loudly instead of laundering unmeasured numbers into pass@k claims.
"""

import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from passatk.harness import load_results

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EVALSET = os.path.join(ROOT, "examples", "passatk-evalset-20261202.json")
MEASURED = os.path.join(ROOT, "receipts", "passatk-evalset-measured-20261202.json")
HARNESS = os.path.join(ROOT, "receipts", "passatk-evalset-20261202.json")


class EvalSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = load_results(EVALSET)
        with open(MEASURED, "r", encoding="utf-8") as f:
            cls.measured = json.load(f)
        with open(HARNESS, "r", encoding="utf-8") as f:
            cls.harness = json.load(f)

    def test_at_least_10000_targets(self):
        self.assertGreaterEqual(len(self.results["targets"]), 10000)

    def test_ids_unique(self):
        ids = [t["id"] for t in self.results["targets"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_samples_all_boolean(self):
        for t in self.results["targets"]:
            self.assertTrue(t["samples"], t["id"])
            self.assertTrue(all(isinstance(s, bool) for s in t["samples"]), t["id"])

    def test_every_target_n_at_least_10(self):
        for t in self.results["targets"]:
            self.assertGreaterEqual(len(t["samples"]), 10, t["id"])

    def test_counts_match_measured_receipt(self):
        per_target = {r["id"]: r for r in self.measured["per_target"]}
        self.assertEqual(len(per_target), len(self.results["targets"]))
        for t in self.results["targets"]:
            rec = per_target[t["id"]]
            n = len(t["samples"])
            c = sum(1 for s in t["samples"] if s)
            self.assertEqual(n, rec["n"], t["id"])
            self.assertEqual(c, rec["c"], t["id"])

    def test_measured_receipt_is_measurement_kind(self):
        self.assertEqual(self.measured["kind"], "measurement")

    def test_harness_receipt_chains_to_measured(self):
        with open(MEASURED, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(self.harness["prior_receipt"], sha)

    def test_harness_receipt_measured_all_targets(self):
        # honest aggregate: every k in the harness receipt measured all 22
        res = self.harness["result"]["aggregate"]
        for k in ("1", "5", "10"):
            self.assertEqual(res[k]["targets_measured"], len(self.results["targets"]))


if __name__ == "__main__":
    unittest.main()
