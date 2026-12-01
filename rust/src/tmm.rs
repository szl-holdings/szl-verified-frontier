//! coffee_tmm_1d:v1 rust kernel - mirrors coffee/solver.py operation order
//! exactly (back-to-front recursion, eta==0 bypass, same argument construction).
//! Adjudicated by Kimi DTX12-TMM-0410Z-c58e93 (conditional design approval,
//! recorded advisory, never enforced): tolerance-differential contract with
//! provisional WithinAbs tol 1e-12; bit-exactness is forensic only, because
//! CPython cmath (C99 libm complex internals) is not bit-identical to a
//! Rust stdlib implementation cross-platform. No physics certification.

pub const TWO_PI: f64 = 2.0 * std::f64::consts::PI;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Cx {
    pub re: f64,
    pub im: f64,
}

impl Cx {
    pub fn new(re: f64, im: f64) -> Self {
        Cx { re, im }
    }
    pub fn add(self, o: Cx) -> Cx {
        Cx::new(self.re + o.re, self.im + o.im)
    }
    pub fn add_r(self, r: f64) -> Cx {
        Cx::new(self.re + r, self.im)
    }
    pub fn sub_r(self, r: f64) -> Cx {
        Cx::new(self.re - r, self.im)
    }
    pub fn mul(self, o: Cx) -> Cx {
        Cx::new(self.re * o.re - self.im * o.im, self.re * o.im + self.im * o.re)
    }
    pub fn mul_r(self, r: f64) -> Cx {
        Cx::new(self.re * r, self.im * r)
    }
    /// Smith-algorithm complex division mirroring CPython _Py_c_quot branch order.
    pub fn div(self, o: Cx) -> Cx {
        let (a, b) = (self.re, self.im);
        let (c, d) = (o.re, o.im);
        if c.abs() >= d.abs() {
            let ratio = d / c;
            let denom = c + d * ratio;
            Cx::new((a + b * ratio) / denom, (b - a * ratio) / denom)
        } else {
            let ratio = c / d;
            let denom = c * ratio + d;
            Cx::new((a * ratio + b) / denom, (b * ratio - a) / denom)
        }
    }
    /// Magnitude via hypot, mirroring python abs(complex).
    pub fn abs(&self) -> f64 {
        self.re.hypot(self.im)
    }
}

/// Principal-branch sqrt for nonnegative real part (covers c* = c*sqrt(1+i*eta)).
/// Smith-style with hypot scaling; explicit zero handling.
pub fn csqrt_nonneg_re(z: Cx) -> Cx {
    if z.re == 0.0 && z.im == 0.0 {
        return Cx::new(0.0, z.im);
    }
    let r = z.re.hypot(z.im);
    let t = ((r + z.re) * 0.5).sqrt();
    if t == 0.0 {
        panic!("coffee_tmm_1d: sqrt degenerate (t == 0)");
    }
    Cx::new(t, z.im / (2.0 * t))
}

/// tan(z) mirroring CPython's cmath.tan construction exactly for moderate |y|:
///   sin(z) = sin(x)*cosh(y) + i*cos(x)*sinh(y)
///   cos(z) = cos(x)*cosh(y) - i*sin(x)*sinh(y)
///   tan(z) = sin(z)/cos(z) via Smith complex division.
/// This matters at quarter-wave poles (the certified example grid hits one at
/// 1715 Hz): a doubled-angle form can hit an exact-zero denominator there,
/// while CPython's form yields a huge finite value (measured 5.44e15).
/// For |y| > 350 (exp overflow zone) a tanh-scaled algebraically-equal form
/// keeps the kernel stable. Fail-closed on non-finite input arguments
/// (adjudicated condition).
pub fn ctan(z: Cx) -> Cx {
    let (x, y) = (z.re, z.im);
    if !x.is_finite() || !y.is_finite() {
        panic!("coffee_tmm_1d: tan argument non-finite");
    }
    if y.abs() > 350.0 {
        // stable: tan(x+iy) = (sin(x) + i*cos(x)*tanh(y)) / (cos(x) - i*sin(x)*tanh(y))
        let th = y.tanh();
        let s = Cx::new(x.sin(), x.cos() * th);
        let c = Cx::new(x.cos(), -x.sin() * th);
        return s.div(c);
    }
    let sin_x = x.sin();
    let cos_x = x.cos();
    let sinh_y = y.sinh();
    let cosh_y = y.cosh();
    let s = Cx::new(sin_x * cosh_y, cos_x * sinh_y);
    let c = Cx::new(cos_x * cosh_y, -sin_x * sinh_y);
    s.div(c)
}

/// Layer tuple: (density, sound_speed, loss_factor, thickness_m).
/// Mirrors solver.surface_impedance recursion exactly, back to front.
pub fn surface_impedance(layers: &[(f64, f64, f64, f64)], f: f64) -> Cx {
    let mut z: Option<Cx> = None;
    for &(rho, c, eta, d) in layers.iter().rev() {
        let mut c_c = Cx::new(c, 0.0);
        if eta != 0.0 {
            // python: c = c * cmath.sqrt(1.0 + 1j*eta)
            c_c = Cx::new(c, 0.0).mul(csqrt_nonneg_re(Cx::new(1.0, eta)));
        }
        let zc = Cx::new(rho, 0.0).mul(c_c); // python: Zc = density * c
        let k = Cx::new(TWO_PI * f, 0.0).div(c_c); // python: TWO_PI * f / c
        let t = ctan(k.mul_r(d)); // python: t = cmath.tan(k * d)
        z = Some(match z {
            // python rigid: -1j * Zc / t
            None => Cx::new(-0.0, -1.0).mul(zc).div(t),
            // python loaded: Zc * (z + 1j*Zc*t) / (Zc + 1j*z*t)
            Some(zl) => {
                let num = zl.add(Cx::new(0.0, 1.0).mul(zc).mul(t));
                let den = zc.add(Cx::new(0.0, 1.0).mul(zl).mul(t));
                zc.mul(num).div(den)
            }
        });
    }
    z.expect("coffee_tmm_1d: at least one layer required")
}

/// alpha = 1 - |(Zs - Z0)/(Zs + Z0)|^2, python operation order (hypot then square).
pub fn absorption_at(layers: &[(f64, f64, f64, f64)], z0: f64, f: f64) -> f64 {
    let zs = surface_impedance(layers, f);
    let r = zs.sub_r(z0).div(zs.add_r(z0));
    let m = r.abs();
    1.0 - m * m
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn complex_mul_div_roundtrip() {
        let a = Cx::new(1.5, -0.25);
        let b = Cx::new(0.75, 1.25);
        let q = a.mul(b).div(b);
        assert!((q.re - a.re).abs() < 1e-12 && (q.im - a.im).abs() < 1e-12);
    }

    #[test]
    fn csqrt_principal_branch_eta_case() {
        let s = csqrt_nonneg_re(Cx::new(1.0, 0.6));
        assert!((s.re * s.re - s.im * s.im - 1.0).abs() < 1e-12);
        assert!((2.0 * s.re * s.im - 0.6).abs() < 1e-12);
        assert!(s.re > 0.0);
    }

    #[test]
    fn eta_zero_bypass_is_real_c() {
        // eta == 0 must not touch the sqrt path (adjudicated condition):
        // rigid single layer with real Zc, k -> purely imaginary surface impedance.
        let z = surface_impedance(&[(1200.0, 340.0, 0.0, 0.05)], 1000.0);
        assert!(z.re.abs() < 1e-9);
    }

    #[test]
    fn rigid_and_loaded_branches_both_alive() {
        // Certified example shape: lossy foam loaded by an air gap over rigid wall.
        let layers = [(8.0, 80.0, 0.6, 0.10), (1.2, 343.0, 0.0, 0.15)];
        let z0 = 1.2 * 343.0;
        for f in [200.0, 690.0, 1000.0, 1715.0, 2000.0] {
            let a = absorption_at(&layers, z0, f);
            assert!(
                (-1e-9..=1.0 + 1e-9).contains(&a),
                "alpha out of range at {} Hz: {}",
                f,
                a
            );
        }
    }

    #[test]
    fn ctan_stable_at_overflow_scale_imag() {
        // |y| beyond the exp overflow zone must stay finite via the tanh branch.
        let t = ctan(Cx::new(0.0, 1e308));
        assert!(t.re.abs() < 1e-9 && (t.im - 1.0).abs() < 1e-9);
    }

    #[test]
    fn ctan_fail_closed_on_nonfinite_input() {
        let r = std::panic::catch_unwind(|| ctan(Cx::new(0.0, f64::INFINITY)));
        assert!(r.is_err(), "tan must fail closed on non-finite input");
    }

    #[test]
    fn ctan_matches_real_tan_when_imag_zero() {
        for x in [0.1, 1.0, 3.0, 10.0] {
            let t = ctan(Cx::new(x, 0.0));
            let expected = x.tan();
            assert!(
                (t.re - expected).abs() < 1e-9 * (1.0 + expected.abs()),
                "x={} t={:?} expected={}",
                x,
                t,
                expected
            );
        }
    }

    #[test]
    fn ctan_huge_finite_at_quarter_wave_pole() {
        // 1715 Hz air-gap pole: must yield a huge FINITE value like CPython's
        // cmath.tan (measured 5.44e15 on the reference platform), never a
        // division-by-exact-zero panic.
        let x = 2.0 * std::f64::consts::PI * 1715.0 / 343.0 * 0.15;
        let t = ctan(Cx::new(x, 0.0));
        assert!(t.im.abs() < 1e-6, "pole tan must be essentially real: {:?}", t);
        assert!(t.re.abs() > 1e6, "pole tan must be huge finite: {:?}", t);
        assert!(t.re.is_finite());
    }
}
