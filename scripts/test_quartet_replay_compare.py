import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from quartet_replay_compare import Rejected, compare, json_exact_equal, load


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.contract = json.loads((root / "scripts/fixtures/quartet_replay/coffee-comparison-contract-v1.json").read_text())
        self.receipt = {
            "schema": "szl-receipt/v1", "kind": "certificate",
            "contract_id": self.contract["contractId"], "kernel_version": 1,
            "inputs_sha256": {"coffee_program": "a" * 64},
            "fp_mode": "f64", "backend": "reference", "tolerances": {},
            "assumptions": [], "prior_receipt": None, "created_at": "2026-01-01T00:00:00Z",
            "toolchain": {"plane": "python-reference", "python": "3.12.10"},
            "result": {"band": {"start_hz": 690.0, "end_hz": 2000.0,
                                "alpha_min": 0.9, "alpha_peak": 0.95},
                       "alpha_min_grid": 0.36656618183616707,
                       "alpha_peak_grid": 0.9919885512396922,
                       "points": 361, "certified": True},
        }

    def check(self, left, right, contract=None, reason=None):
        if reason is None:
            result = compare(left, right, contract or self.contract)
            self.assertEqual(result["status"], "HOLD")
        else:
            with self.assertRaisesRegex(Rejected, reason):
                compare(left, right, contract or self.contract)

    def test_real_windows_wsl_receipts(self):
        root = Path(__file__).resolve().parents[2]
        left = root / "replay-evidence/exact-coffee-receipt.json"
        right = Path("C:/Users/steph/SZL/replay-6252fde/coffee-receipt.json")
        if not left.is_file() or not right.is_file():
            self.skipTest("external replay receipts unavailable")
        result = compare(json.loads(left.read_text()), json.loads(right.read_text()), self.contract)
        self.assertEqual(result["status"], "HOLD")
        self.assertEqual(result["witnessDigestsEqual"], True)

    def test_one_ulp_difference_within_candidate(self):
        other = copy.deepcopy(self.receipt)
        other["result"]["alpha_min_grid"] = 0.3665661818361673
        other["created_at"] = "2027-01-01T00:00:00Z"
        self.check(self.receipt, other)

    def test_boundary_accepted_and_excess_rejected(self):
        other = copy.deepcopy(self.receipt)
        other["result"]["alpha_min_grid"] += self.contract["numericSelectors"]["/result/alpha_min_grid"]["absolute"]
        self.check(self.receipt, other)
        other["result"]["alpha_min_grid"] += 2 ** -52
        self.check(self.receipt, other, reason="TOLERANCE_EXCEEDED")

    def test_input_decision_grid_and_metadata_fail_closed(self):
        for selector, value in [("input", "b" * 64), ("decision", False), ("grid", 691.0), ("points", 360)]:
            other = copy.deepcopy(self.receipt)
            if selector == "input": other["inputs_sha256"]["coffee_program"] = value
            elif selector == "decision": other["result"]["certified"] = value
            elif selector == "grid": other["result"]["band"]["start_hz"] = value
            else: other["result"]["points"] = value
            self.check(self.receipt, other, reason="EXACT_MISMATCH")
        other = copy.deepcopy(self.receipt)
        other["backend"] = "different"
        self.check(self.receipt, other, reason="METADATA_MISMATCH")

    def test_nonfinite_missing_and_malformed_tolerance_rejected(self):
        for value in [float("nan"), float("inf"), "0.36", None]:
            other = copy.deepcopy(self.receipt)
            other["result"]["alpha_min_grid"] = value
            self.check(self.receipt, other, reason="NONFINITE_NUMERIC_OUTPUT")
        other = copy.deepcopy(self.receipt)
        del other["result"]["alpha_min_grid"]
        self.check(self.receipt, other, reason="MISSING_SELECTOR")
        contract = copy.deepcopy(self.contract)
        contract["numericSelectors"]["/result/alpha_min_grid"]["absolute"] = -1
        self.check(self.receipt, self.receipt, contract, "BAD_TOLERANCE")

    def test_contract_cannot_self_authorize_production(self):
        contract = copy.deepcopy(self.contract)
        contract["status"] = "PASS"
        self.check(self.receipt, self.receipt, contract, "UNAUTHORIZED_COMPARISON_CONTRACT")

    def test_json_duplicate_keys_and_bad_containers_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.json"
            path.write_text('{"status": "CANDIDATE_NOT_PRODUCTION_AUTHORIZED", "status": "PASS"}')
            with self.assertRaisesRegex(Rejected, "DUPLICATE_JSON_KEY"):
                load(path)
        for field, value in [("exactSelectors", ["/result/points", "/result/points"]),
                             ("numericSelectors", []), ("requiredMetadataEquality", "schema")]:
            contract = copy.deepcopy(self.contract)
            contract[field] = value
            self.check(self.receipt, self.receipt, contract, "DUPLICATE_SELECTOR|BAD_NUMERIC_SELECTORS|BAD_SELECTOR_LIST")

    def test_selector_overlap_rejected_and_witness_alias_deduplicated(self):
        contract = copy.deepcopy(self.contract)
        contract["exactSelectors"].append("/result/certified")
        self.check(self.receipt, self.receipt, contract, "DUPLICATE_OR_OVERLAPPING_SELECTOR")
        contract = copy.deepcopy(self.contract)
        contract["exactSelectors"].append("/result/alpha_min_grid")
        self.check(self.receipt, self.receipt, contract, "EXACT_NUMERIC_SELECTOR_OVERLAP")
        result = compare(self.receipt, copy.deepcopy(self.receipt), self.contract)
        self.assertEqual(result["exactSelectorsEqual"].count("/inputs_sha256/coffee_program"), 1)

    def test_json_equality_separates_bool_number_and_numeric_representations(self):
        self.assertFalse(json_exact_equal(True, 1))
        self.assertFalse(json_exact_equal(1, 1.0))
        self.assertFalse(json_exact_equal({"x": True}, {"x": 1}))
        other = copy.deepcopy(self.receipt)
        other["result"]["certified"] = 1
        self.check(self.receipt, other, reason="EXACT_MISMATCH")
        other = copy.deepcopy(self.receipt)
        other["kernel_version"] = True
        self.check(self.receipt, other, reason="METADATA_MISMATCH")

    def test_expected_metadata_and_toolchain_are_authenticated(self):
        for field, value in [("schema", "wrong"), ("kind", "observation")]:
            other = copy.deepcopy(self.receipt)
            other[field] = value
            self.check(self.receipt, other, reason="UNEXPECTED_METADATA")
        other = copy.deepcopy(self.receipt)
        del other["toolchain"]
        self.check(self.receipt, other, reason="TOOLCHAIN_OBJECT_REQUIRED")
        other = copy.deepcopy(self.receipt)
        other["toolchain"]["python"] = "3.14.4"
        result = compare(self.receipt, other, self.contract)
        self.assertFalse(result["toolchainExactEqual"])

    def test_overflowing_tolerance_arithmetic_rejected(self):
        other = copy.deepcopy(self.receipt)
        other["result"]["alpha_min_grid"] = -1e308
        self.receipt["result"]["alpha_min_grid"] = 1e308
        self.check(self.receipt, other, reason="NONFINITE_TOLERANCE_ARITHMETIC")
        contract = copy.deepcopy(self.contract)
        contract["numericSelectors"]["/result/alpha_min_grid"] = {"absolute": 1e308, "relative": 1.0}
        self.check(self.receipt, self.receipt, contract, "NONFINITE_TOLERANCE_ARITHMETIC")


if __name__ == "__main__":
    unittest.main(verbosity=2)
