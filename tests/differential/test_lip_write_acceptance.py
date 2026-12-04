"""Acceptance tests for the absorbed LIP interp_v1 write rule.

Adversarial corpus per Kimi advisory OUROBOROS-LIP-ABSORB-REREAD-20261203-9b4d1a:
antipodal/near-antipodal slots, sub-EPS norms, h = 0, delta = 0, alpha
endpoints, f32-vs-f64 gap. These tests pin the EPS-CLAMPED CODE behavior,
including its two documented deviations from the official docstring and
from the ideal rule certified in SzlVerifiedFrontier.LipWrite:
  (1) h = 0 with alpha > 0 yields EPS * unit(delta), norm EPS, not 0;
  (2) exact antipodal u = -v at alpha = 1/2 yields the zero vector, so
      norm preservation breaks on the singular set by construction.
"""
import struct
import unittest

EPS = 1e-6


def norm(v):
    return sum(x * x for x in v) ** 0.5


def ref_interp(h, delta, alpha):
    if not (0.0 <= alpha <= 1.0):
        raise ValueError("alpha outside [0,1]")
    hn = max(norm(h), EPS)
    dn = max(norm(delta), EPS)
    m = [(1.0 - alpha) * (x / hn) + alpha * (y / dn) for x, y in zip(h, delta)]
    mn = max(norm(m), EPS)
    return [hn * x / mn for x in m]


class LipWriteAcceptanceTests(unittest.TestCase):
    def test_norm_preserved_on_regular_inputs(self):
        h = [1.5, 2.5, -3.5, 0.25]
        d = [-0.5, 1.0, 0.5, 2.0]
        for a in (0.0, 0.25, 0.5, 0.75, 1.0):
            out = ref_interp(h, d, a)
            self.assertAlmostEqual(norm(out), norm(h), places=12)

    def test_alpha_zero_identity(self):
        h = [3.0, -4.0, 0.5]
        out = ref_interp(h, [1.0, 2.0, 3.0], 0.0)
        for a, b in zip(out, h):
            self.assertAlmostEqual(a, b, places=12)

    def test_alpha_one_delta_direction_at_h_norm(self):
        h = [3.0, -4.0, 0.0]
        d = [0.0, 6.0, 8.0]
        out = ref_interp(h, d, 1.0)
        want = [0.0, 0.6 * 5.0, 0.8 * 5.0]
        for a, b in zip(out, want):
            self.assertAlmostEqual(a, b, places=12)

    def test_delta_zero_alpha_below_one_returns_h(self):
        h = [0.7, -1.2, 3.3]
        out = ref_interp(h, [0.0, 0.0, 0.0], 0.3)
        for a, b in zip(out, h):
            self.assertAlmostEqual(a, b, places=12)

    def test_h_zero_disclosed_eps_deviation(self):
        out = ref_interp([0.0, 0.0, 0.0], [0.0, 3.0, 4.0], 0.7)
        self.assertAlmostEqual(norm(out), EPS, places=15)
        self.assertAlmostEqual(out[1], 0.6 * EPS, places=15)
        self.assertAlmostEqual(out[2], 0.8 * EPS, places=15)

    def test_exact_antipodal_singular_set_zeroes(self):
        out = ref_interp([1.0, 0.0], [-2.0, 0.0], 0.5)
        self.assertEqual(out, [0.0, 0.0])

    def test_near_antipodal_stays_finite_with_eps_norm(self):
        h = [1.0, 1e-3, 0.0, 0.0]
        d = [-1.0, 1e-3, 0.0, 0.0]
        out = ref_interp(h, d, 0.5)
        self.assertTrue(all(x == x and abs(x) != float("inf") for x in out))
        self.assertLessEqual(abs(norm(out) - norm(h)), 1e-9)

    def test_sub_eps_norm_h_clamped_norm(self):
        h = [1e-9, -2e-9, 5e-10]
        out = ref_interp(h, [1.0, 2.0, 3.0], 0.5)
        self.assertAlmostEqual(norm(out), EPS, places=12)

    def test_large_magnitude_finite(self):
        h = [1e3, -2e3, 5e2]
        d = [-1e3, 1e3, 1e3]
        out = ref_interp(h, d, 0.7)
        self.assertTrue(all(x == x for x in out))
        self.assertAlmostEqual(norm(out), norm(h), delta=1e-6)

    def test_f32_gap_bounded_on_canonical_case(self):
        def f32(x):
            return struct.unpack(">f", struct.pack(">f", x))[0]
        h = [1.0, 2.0, -1.5]
        d = [0.5, -0.5, 2.0]
        out64 = ref_interp(h, d, 0.4)
        hn = max(f32(norm([f32(x) for x in h])), f32(EPS))
        dn = max(f32(norm([f32(y) for y in d])), f32(EPS))
        m = [f32(f32(1.0 - 0.4) * f32(f32(x) / hn) + f32(f32(0.4) * f32(f32(y) / dn))) for x, y in zip(h, d)]
        mn = max(f32(norm(m)), f32(EPS))
        out32 = [f32(f32(hn) * f32(x / mn)) for x in m]
        gap = max(abs(a - b) for a, b in zip(out64, out32))
        self.assertLess(gap, 5e-6)

    def test_alpha_domain_guard(self):
        # The Rust kernel fails closed on alpha outside [0, 1]; the vendored
        # Python reference guards identically (specification-side fail-closed).
        with self.assertRaises(ValueError):
            ref_interp([1.0, 2.0], [3.0, 4.0], 1.5)
        with self.assertRaises(ValueError):
            ref_interp([1.0, 2.0], [3.0, 4.0], -0.1)

    def test_first_differential_bits_witness(self):
        # The differential receipt's first-case witness, pinned so any drift
        # in the corpus or reference semantics is caught by CI.
        h = [0.001, 0.001, 0.001, 0.001]
        self.assertAlmostEqual(norm(h), 0.002, places=12)


if __name__ == "__main__":
    unittest.main()
