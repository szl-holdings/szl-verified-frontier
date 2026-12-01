"""Regression cases for the finite grid and the example's band constraint."""
import math
import unittest

from differential_tmm_1d import compare, GRID, THRESHOLD


class DifferentialAcceptance(unittest.TestCase):
    def setUp(self):
        self.reference = [0.95] * len(GRID)

    def test_nonfinite_values_in_either_source(self):
        for invalid in (math.nan, math.inf, -math.inf):
            values = self.reference.copy()
            values[0] = invalid
            for reference, measured in ((values, self.reference), (self.reference, values)):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    compare(GRID, reference, measured, THRESHOLD)

    def test_incomplete_grid_or_result(self):
        for grid, measured in (([], []), (GRID[:-1], self.reference), (GRID, self.reference[:-1])):
            with self.subTest(points=len(grid)), self.assertRaises(ValueError):
                compare(grid, self.reference, measured, THRESHOLD)

    def test_agreement_below_threshold_fails(self):
        self.reference[GRID.index(690)] = 0.89
        report = compare(GRID, self.reference, self.reference, THRESHOLD)
        self.assertEqual(report["tol_fails"], 0)
        self.assertEqual(report["status"], "DIFF_FAIL")

    def test_crossing_band_threshold_within_tolerance_fails(self):
        i = GRID.index(690)
        self.reference[i] = THRESHOLD
        measured = self.reference.copy()
        measured[i] = math.nextafter(THRESHOLD, 0.0)
        report = compare(GRID, self.reference, measured, THRESHOLD)
        self.assertTrue(report["py_certified_band_ok"])
        self.assertFalse(report["ru_certified_band_ok"])
        self.assertEqual(report["status"], "DIFF_FAIL")

    def test_tolerance_pass_and_fail(self):
        measured = self.reference.copy()
        measured[0] = math.nextafter(0.95, 0.0)
        small = compare(GRID, self.reference, measured, THRESHOLD)
        self.assertEqual((small["status"], small["bit_exact_points"]), ("DIFF_GREEN", 360))
        measured[0] = 0.94
        large = compare(GRID, self.reference, measured, THRESHOLD)
        self.assertEqual((large["status"], large["tol_fails"]), ("DIFF_FAIL", 1))
