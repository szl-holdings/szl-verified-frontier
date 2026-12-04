//! lip_write_interp_v1:v1 - LIP slot write rule, absorbed from
//! PolymathicAI/AI-Mindmeld v1.1.0 (src/latent_interconnect/writes/rule.py,
//! arXiv:2610.30215 "AI Mindmeld: A Latent Interconnect Protocol").
//!
//! REFERENCE mirrors the official EPS-clamped code exactly: EPS = 1e-6,
//! u = h/max(|h|,EPS), v = delta/max(|delta|,EPS), m = (1-a)u + av,
//! out = max(|h|,EPS) * m / max(|m|,EPS), f64 math.
//!
//! HONESTY LEDGER (Kimi advisory OUROBOROS-LIP-ABSORB-REREAD-20261203-9b4d1a):
//! - The official docstring says "h = 0 gives 0", but the EPS code path at
//!   h = 0, alpha > 0, delta != 0 yields EPS * unit(delta) (norm EPS), NOT 0.
//!   Our tests pin the CODE's actual behavior and disclose the deviation.
//! - At exact antipodal u = -v with alpha = 1/2, m = 0 and the clamp maps the
//!   singularity to out = 0: norm preservation breaks on this singular set
//!   by construction. Pinned by test, disclosed, never idealized away.
//! - The Lean module SzlVerifiedFrontier.LipWrite certifies the IDEAL
//!   (unclamped, x/0 = 0) rule over the reals; the gap between the ideal
//!   rule and this float/EPS implementation is measured by the differential
//!   corpus, not certified. A certified real-number theorem plus a float
//!   differential test is not a certified float theorem.

/// EPS clamp constant, identical to the official rule.py.
pub const LIP_EPS: f64 = 1e-6;

/// Floating-point mode pin: reference op order, EPS clamps, f64.
pub const FP_MODE_LIP_WRITE: &str = "f64/eps-clamped/reference-op-order";

/// Versioned contract id for this kernel.
pub fn contract_id() -> String {
    "szl-verified-frontier/lip_write_interp_v1:v1".to_string()
}

fn norm(v: &[f64]) -> f64 {
    v.iter().map(|&x| x * x).sum::<f64>().sqrt()
}

fn norm_f32(v: &[f32]) -> f32 {
    v.iter().map(|&x| x * x).sum::<f32>().sqrt()
}

/// Reference mirror of the official interp_v1 (f64 path).
pub fn interp_reference(h: &[f64], delta: &[f64], alpha: f64) -> Result<Vec<f64>, String> {
    if h.len() != delta.len() {
        return Err("length mismatch".to_string());
    }
    if h.is_empty() {
        return Err("empty input".to_string());
    }
    if !(0.0..=1.0).contains(&alpha) {
        return Err("alpha outside [0,1]".to_string());
    }
    let hn = norm(h).max(LIP_EPS);
    let dn = norm(delta).max(LIP_EPS);
    let mut m = vec![0.0f64; h.len()];
    for i in 0..h.len() {
        let u = h[i] / hn;
        let v = delta[i] / dn;
        m[i] = (1.0 - alpha) * u + alpha * v;
    }
    let mn = norm(&m).max(LIP_EPS);
    Ok(m.iter().map(|&x| hn * x / mn).collect())
}

/// Optimized route: hoisted reciprocal norms, single pass, same semantics.
/// The reference-vs-optimized differential must stay within tight f64 bounds.
pub fn interp_fused(h: &[f64], delta: &[f64], alpha: f64) -> Result<Vec<f64>, String> {
    if h.len() != delta.len() {
        return Err("length mismatch".to_string());
    }
    if h.is_empty() {
        return Err("empty input".to_string());
    }
    if !(0.0..=1.0).contains(&alpha) {
        return Err("alpha outside [0,1]".to_string());
    }
    let hn = norm(h).max(LIP_EPS);
    let dn = norm(delta).max(LIP_EPS);
    let inv_hn = 1.0 / hn;
    let inv_dn = 1.0 / dn;
    let beta = 1.0 - alpha;
    let m: Vec<f64> = h
        .iter()
        .zip(delta.iter())
        .map(|(&x, &y)| beta * (x * inv_hn) + alpha * (y * inv_dn))
        .collect();
    let mn = norm(&m).max(LIP_EPS);
    let scale = hn / mn;
    Ok(m.into_iter().map(|x| x * scale).collect())
}

/// f32 path mirroring the official promote_types(f32, f32) = f32 behavior.
/// Used to measure the f32-vs-f64 gap honestly on the corpus.
pub fn interp_reference_f32(h: &[f32], delta: &[f32], alpha: f32) -> Result<Vec<f32>, String> {
    if h.len() != delta.len() {
        return Err("length mismatch".to_string());
    }
    if h.is_empty() {
        return Err("empty input".to_string());
    }
    if !(0.0..=1.0).contains(&alpha) {
        return Err("alpha outside [0,1]".to_string());
    }
    let hn = norm_f32(h).max(LIP_EPS as f32);
    let dn = norm_f32(delta).max(LIP_EPS as f32);
    let mut m = vec![0.0f32; h.len()];
    for i in 0..h.len() {
        let u = h[i] / hn;
        let v = delta[i] / dn;
        m[i] = (1.0 - alpha) * u + alpha * v;
    }
    let mn = norm_f32(&m).max(LIP_EPS as f32);
    Ok(m.iter().map(|&x| hn * x / mn).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn normv(v: &[f64]) -> f64 {
        norm(v)
    }

    #[test]
    fn contract_shape() {
        assert_eq!(contract_id(), "szl-verified-frontier/lip_write_interp_v1:v1");
        assert_eq!(LIP_EPS, 1e-6);
    }

    #[test]
    fn alpha_zero_returns_h() {
        let h = vec![3.0, -4.0, 0.5];
        let d = vec![1.0, 2.0, 3.0];
        let out = interp_reference(&h, &d, 0.0).unwrap();
        for (a, b) in out.iter().zip(h.iter()) {
            assert!((a - b).abs() < 1e-12, "got {} want {}", a, b);
        }
    }

    #[test]
    fn alpha_one_is_delta_direction_at_h_norm() {
        let h = vec![3.0, -4.0, 0.0];
        let d = vec![0.0, 6.0, 8.0]; // unit direction (0, 0.6, 0.8)
        let out = interp_reference(&h, &d, 1.0).unwrap();
        let hn = 5.0;
        let want = vec![0.0, 0.6 * hn, 0.8 * hn];
        for (a, b) in out.iter().zip(want.iter()) {
            assert!((a - b).abs() < 1e-12);
        }
    }

    #[test]
    fn norm_preserved_on_regular_inputs() {
        let h = vec![1.5, 2.5, -3.5, 0.25];
        let d = vec![-0.5, 1.0, 0.5, 2.0];
        for a in [0.0, 0.25, 0.5, 0.75, 1.0] {
            let out = interp_reference(&h, &d, a).unwrap();
            assert!(
                (normv(&out) - normv(&h)).abs() < 1e-9,
                "alpha {} norm {} want {}",
                a,
                normv(&out),
                normv(&h)
            );
        }
    }

    #[test]
    fn delta_zero_alpha_below_one_returns_h() {
        let h = vec![0.7, -1.2, 3.3];
        let d = vec![0.0, 0.0, 0.0];
        let out = interp_reference(&h, &d, 0.3).unwrap();
        for (a, b) in out.iter().zip(h.iter()) {
            assert!((a - b).abs() < 1e-12);
        }
    }

    #[test]
    fn h_zero_disclosed_eps_deviation() {
        // Official docstring claims h = 0 gives 0; the EPS code path actually
        // yields EPS * unit(delta) (norm EPS) for alpha > 0. We pin the CODE.
        let h = vec![0.0, 0.0, 0.0];
        let d = vec![0.0, 3.0, 4.0];
        let out = interp_reference(&h, &d, 0.7).unwrap();
        let n = normv(&out);
        assert!((n - LIP_EPS).abs() < 1e-15, "norm {} want EPS {}", n, LIP_EPS);
        // direction: unit(delta) = (0, 0.6, 0.8)
        assert!((out[1] - 0.6 * LIP_EPS).abs() < 1e-15);
        assert!((out[2] - 0.8 * LIP_EPS).abs() < 1e-15);
    }

    #[test]
    fn exact_antipodal_singularity_pinned() {
        // u = -v, alpha = 1/2 -> m = 0 -> clamp maps to out = 0.
        // Norm preservation breaks on this singular set BY CONSTRUCTION.
        let h = vec![1.0, 0.0];
        let d = vec![-2.0, 0.0];
        let out = interp_reference(&h, &d, 0.5).unwrap();
        assert_eq!(out, vec![0.0, 0.0]);
    }

    #[test]
    fn deterministic_replay_same_bits() {
        let h: Vec<f64> = (1..=32).map(|i| i as f64 * 0.125 - 2.0).collect();
        let d: Vec<f64> = (1..=32).map(|i| (i as f64 * 0.5) - 8.0).collect();
        let r1 = interp_reference(&h, &d, 0.37).unwrap();
        let r2 = interp_reference(&h, &d, 0.37).unwrap();
        assert_eq!(
            r1.iter().map(|x| x.to_bits()).collect::<Vec<_>>(),
            r2.iter().map(|x| x.to_bits()).collect::<Vec<_>>()
        );
    }

    #[test]
    fn length_mismatch_fails_closed() {
        assert!(interp_reference(&[1.0], &[1.0, 2.0], 0.5).is_err());
        assert!(interp_fused(&[1.0], &[1.0, 2.0], 0.5).is_err());
    }

    #[test]
    fn alpha_domain_fails_closed() {
        assert!(interp_reference(&[1.0], &[1.0], 1.5).is_err());
        assert!(interp_reference(&[1.0], &[1.0], -0.1).is_err());
    }
}
