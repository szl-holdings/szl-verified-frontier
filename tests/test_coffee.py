"""COFFEE v0.1 test suite.

Covers: lexing/parsing, canonical determinism, validation (fail-closed),
solver physics sanity, certificate chain, end-to-end determinism, and the
independent certificate checker (cross-method agreement + tamper rejection).
Pure standard library. Green here = the reference slice is internally
consistent and deterministic; nothing is certified physics.
"""

import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from coffee import canonical, certificate, checker, parser, solver, validate  # noqa: E402
from coffee.checker import CertificateRejected  # noqa: E402
from coffee.lexer import CoffeeSyntaxError  # noqa: E402
from coffee.validate import CoffeeValidationError  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "multilayer_absorber.coffee")

with open(EXAMPLE, "r", encoding="utf-8") as _f:
    EXAMPLE_SOURCE = _f.read()


class LexerParserTests(unittest.TestCase):
    def test_example_parses(self):
        tree = parser.parse(EXAMPLE_SOURCE)
        self.assertEqual(
            sorted(tree.materials.keys()), ["air", "porous_foam"]
        )
        self.assertEqual(len(tree.stacks["absorber"].layers), 2)
        self.assertEqual(tree.stacks["absorber"].backing, "rigid")
        self.assertEqual(tree.bands["broadband"].f_min[0], 200.0)
        self.assertEqual(tree.bands["broadband"].f_max[0], 2000.0)
        self.assertEqual(tree.bands["broadband"].points[0], 361)

    def test_bad_char_fails_closed(self):
        with self.assertRaises(CoffeeSyntaxError):
            parser.parse("material air { density: 1.2 @ }")

    def test_missing_brace_fails_closed(self):
        with self.assertRaises(CoffeeSyntaxError):
            parser.parse("material air { density: 1.2")

    def test_comments_ignored(self):
        tree = parser.parse("# only a comment\nmaterial air { density: 1.2 }")
        self.assertEqual(tree.materials["air"].density[0], 1.2)

    def test_unknown_statement_fails_closed(self):
        with self.assertRaises(CoffeeSyntaxError):
            parser.parse("frobnicate air {}")


class CanonicalTests(unittest.TestCase):
    def test_canonical_deterministic(self):
        t1 = parser.parse(EXAMPLE_SOURCE)
        t2 = parser.parse(EXAMPLE_SOURCE)
        self.assertEqual(canonical.canonical_sha256(t1), canonical.canonical_sha256(t2))

    def test_canonical_stable_shape(self):
        can = canonical.canonical_form(parser.parse(EXAMPLE_SOURCE))
        self.assertEqual(can["schema"], "coffee/v0.1")
        self.assertEqual(
            can["materials"]["air"],
            {"density": 1.2, "sound_speed": 343.0, "loss_factor": 0.0},
        )
        self.assertEqual(
            can["stacks"]["absorber"]["layers"][0],
            {"material": "porous_foam", "thickness_m": 0.10},
        )


class ValidationTests(unittest.TestCase):
    def _valid_tree(self):
        return parser.parse(EXAMPLE_SOURCE)

    def test_example_valid(self):
        self.assertTrue(validate.validate(self._valid_tree()))

    def test_negative_density_rejected(self):
        tree = self._valid_tree()
        tree.materials["porous_foam"].density = (-1.0, None)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)

    def test_unknown_material_reference_rejected(self):
        source = EXAMPLE_SOURCE.replace("layer porous_foam", "layer mystery_foam")
        tree = parser.parse(source)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)

    def test_bad_band_order_rejected(self):
        source = EXAMPLE_SOURCE.replace("from: 200 Hz", "from: 20000 Hz")
        tree = parser.parse(source)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)

    def test_missing_backing_rejected(self):
        source = EXAMPLE_SOURCE.replace("    backing rigid,\n", "")
        tree = parser.parse(source)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)

    def test_bad_unit_rejected(self):
        source = EXAMPLE_SOURCE.replace("density: 1.2 kg/m3", "density: 1.2 Hz")
        tree = parser.parse(source)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)

    def test_threshold_range_rejected(self):
        source = EXAMPLE_SOURCE.replace("absorption_min: 0.90", "absorption_min: 1.5")
        tree = parser.parse(source)
        with self.assertRaises(CoffeeValidationError):
            validate.validate(tree)


class SolverTests(unittest.TestCase):
    def setUp(self):
        self.can = canonical.canonical_form(parser.parse(EXAMPLE_SOURCE))

    def test_alphas_in_range(self):
        sol = solver.solve_band(self.can, "broadband_absorber")
        for a in sol["alphas"]:
            self.assertGreaterEqual(a, -1e-9)
            self.assertLessEqual(a, 1.0 + 1e-9)

    def test_grid_shape(self):
        sol = solver.solve_band(self.can, "broadband_absorber")
        self.assertEqual(len(sol["frequencies_hz"]), 361)
        self.assertAlmostEqual(sol["frequencies_hz"][0], 200.0)
        self.assertAlmostEqual(sol["frequencies_hz"][-1], 2000.0)
        self.assertAlmostEqual(sol["df_hz"], 5.0)

    def test_lossy_foam_absorbs_meaningfully(self):
        sol = solver.solve_band(self.can, "broadband_absorber")
        self.assertGreater(max(sol["alphas"]), 0.80)

    def test_band_found_for_example(self):
        sol = solver.solve_band(self.can, "broadband_absorber")
        band = solver.find_band(sol)
        self.assertIsNotNone(band)
        self.assertLess(band["start_hz"], band["end_hz"])
        self.assertGreaterEqual(band["alpha_min"], sol["threshold"])
        # band edges must lie on the grid
        self.assertIn(band["start_hz"], sol["frequencies_hz"])
        self.assertIn(band["end_hz"], sol["frequencies_hz"])

    def test_deterministic_replay(self):
        s1 = solver.solve_band(self.can, "broadband_absorber")
        s2 = solver.solve_band(self.can, "broadband_absorber")
        self.assertEqual(s1["alphas"], s2["alphas"])


class CertificateTests(unittest.TestCase):
    def test_end_to_end_receipt(self):
        receipt, _ = certificate.certify(EXAMPLE_SOURCE)
        self.assertEqual(receipt["schema"], "szl-receipt/v1")
        self.assertEqual(receipt["kind"], "certificate")
        self.assertEqual(
            receipt["contract_id"], "szl-verified-frontier/coffee_tmm_1d:v1"
        )
        self.assertTrue(receipt["result"]["certified"])
        self.assertTrue(receipt["assumptions"])
        self.assertIn("coffee_program", receipt["inputs_sha256"])
        self.assertGreater(receipt["tolerances"]["band_edge_resolution_hz"], 0.0)

    def test_chain_links_prior(self):
        r1, _ = certificate.certify(EXAMPLE_SOURCE)
        from szl_verified_frontier.emit_receipt import receipt_sha256
        r2, _ = certificate.certify(
            EXAMPLE_SOURCE, prior_receipt=receipt_sha256(r1)
        )
        self.assertEqual(r2["prior_receipt"], receipt_sha256(r1))

    def test_determinism_minus_timestamp(self):
        r1, _ = certificate.certify(EXAMPLE_SOURCE)
        r2, _ = certificate.certify(EXAMPLE_SOURCE)
        c1 = copy.deepcopy(r1)
        c2 = copy.deepcopy(r2)
        c1.pop("created_at")
        c2.pop("created_at")
        self.assertEqual(json.dumps(c1, sort_keys=True), json.dumps(c2, sort_keys=True))

    def test_invalid_program_never_certifies(self):
        source = EXAMPLE_SOURCE.replace("density: 1.2 kg/m3", "density: -1.2 kg/m3")
        with self.assertRaises(Exception):
            certificate.certify(source)


class CheckerTests(unittest.TestCase):
    """The anti-bandaid plane: certificates validated by an independent
    transfer-matrix re-derivation, and tampered certificates rejected."""

    def setUp(self):
        with open(EXAMPLE, "r", encoding="utf-8") as f:
            self.source = f.read()
        self.receipt, _ = certificate.certify(self.source)

    def test_valid_certificate_passes_independent_check(self):
        report = checker.check_certificate(self.receipt, self.source)
        self.assertTrue(report["valid"])
        self.assertEqual(report["method"], "transfer-matrix (independent)")
        self.assertEqual(
            report["independent_band"]["start_hz"],
            self.receipt["result"]["band"]["start_hz"],
        )

    def test_cross_method_agreement_machine_epsilon(self):
        can = canonical.canonical_form(parser.parse(self.source))
        sol = solver.solve_band(can, "broadband_absorber")
        stack = can["stacks"]["absorber"]["layers"]
        z0 = sol["Z0"]
        for f, a in zip(sol["frequencies_hz"][:64], sol["alphas"][:64]):
            self.assertLess(abs(checker.absorption_matrix(can["materials"], stack, z0, f) - a), 1e-12)

    def test_tampered_band_edge_rejected(self):
        bad = copy.deepcopy(self.receipt)
        bad["result"]["band"]["end_hz"] += 10.0  # 2x the df/2 edge tolerance
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(bad, self.source)

    def test_inflated_alpha_min_rejected(self):
        bad = copy.deepcopy(self.receipt)
        bad["result"]["band"]["alpha_min"] = 0.999999
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(bad, self.source)

    def test_program_hash_mismatch_rejected(self):
        edited = self.source.replace("loss_factor: 0.6", "loss_factor: 0.7")
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(self.receipt, edited)

    def test_missing_field_rejected(self):
        bad = copy.deepcopy(self.receipt)
        del bad["assumptions"]
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(bad, self.source)

    def test_wrong_contract_rejected(self):
        bad = copy.deepcopy(self.receipt)
        bad["contract_id"] = "szl-verified-frontier/someone_elses:v9"
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(bad, self.source)

    def test_false_negative_rejected(self):
        # receipt claims no band while the independent method finds one
        bad = copy.deepcopy(self.receipt)
        bad["result"]["certified"] = False
        bad["result"]["band"] = None
        with self.assertRaises(CertificateRejected):
            checker.check_certificate(bad, self.source)

    def test_committed_demo_receipt_validates(self):
        path = os.path.join(ROOT, "receipts", "phase1-demo-certificate-20261201.json")
        with open(path, "r", encoding="utf-8") as f:
            receipt = json.load(f)
        report = checker.check_certificate(receipt, self.source)
        self.assertTrue(report["valid"])


if __name__ == "__main__":
    unittest.main()
