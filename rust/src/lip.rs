//! lip_mix_f64:v1 / lip_mix_f32:v1 Rust kernels implementing the slot-mix of
//! AI Mindmeld: A Latent Interconnect Protocol (Golkar/Kovalic/Ho 2026,
//! arXiv:2610.30215; reference code Apache-2.0). Eq. 1: the unit direction of
//! the affine mix (1 - alpha)*h + alpha*delta, rescaled to the norm of h.
//!
//! Adjudicated by Kimi AIMM-ABSORB-EXEC-20261204-b52c7e19 (echo exact,
//! recorded advisory, never enforced): f64 property tests at 1e-12, f32
//! smoke at 1e-5, fail-closed Result errors on length mismatch, empty input,
//! alpha outside [0, 1], zero ||h||, zero ||delta||, and the antiparallel
//! midpoint (u = 0 at alpha = 1/2); a naive reference comparison in the test
//! module; bit-exact determinism replay. Denormal-scale inputs whose squared
//! norms underflow to zero also fail closed rather than producing garbage.
//!
//! Governance: discovery-class ONLY. The norm-preservation property is the
//! same key lemma proven in lutar-lean LipInterconnect.lean (norm_lipMix,
//! fail-closed on u != 0). No physics certification, no latent-channel
//! certification; latent channels never gate Lambda decisions.

use crate::ContractId;

impl ContractId {
    /// The LIP slot-mix kernel (AI Mindmeld Eq. 1), f64 variant.
    pub fn lip_mix_f64() -> Self {
        Self {
            namespace: crate::CONTRACT_NAMESPACE.to_string(),
            kernel: "lip_mix_f64".to_string(),
            version: 1,
        }
    }

    /// The LIP slot-mix kernel (AI Mindmeld Eq. 1), f32 variant.
    pub fn lip_mix_f32() -> Self {
        Self {
            namespace: crate::CONTRACT_NAMESPACE.to_string(),
            kernel: "lip_mix_f32".to_string(),
            version: 1,
        }
    }
}

/// Floating-point mode contract: strict left-to-right accumulation, no SIMD,
/// no FMA contraction. Pinned so replay is bit-reproducible on one backend.
pub const FP_MODE_LIP_MIX: &str = "strict-left-to-right/no-simd/no-fma";

/// Strict left-to-right sum of squares (f64). No SIMD, no FMA contraction.
fn norm_sq_f64(x: &[f64]) -> f64 {
    let mut acc: f64 = 0.0;
    for i in 0..x.len() {
        acc += x[i] * x[i];
    }
    acc
}

/// Strict left-to-right sum of squares (f32). No SIMD, no FMA contraction.
fn norm_sq_f32(x: &[f32]) -> f32 {
    let mut acc: f32 = 0.0;
    for i in 0..x.len() {
        acc += x[i] * x[i];
    }
    acc
}

/// LIP slot mix, f64 (AI Mindmeld Eq. 1). Returns the unit direction of
/// (1 - alpha)*h + alpha*delta rescaled to ||h||. The connector may rotate
/// the slot but may not change its scale (the norm_lipMix key lemma).
///
/// Endpoint branches: alpha == 0 returns h unchanged and alpha == 1 returns
/// ||h|| * delta/||delta||, mirroring the proven Lean endpoint lemmas exactly
/// and avoiding avoidable rounding. Fail-closed per advisory
/// AIMM-ABSORB-EXEC-20261204-b52c7e19.
pub fn lip_mix_f64(h: &[f64], delta: &[f64], alpha: f64) -> Result<Vec<f64>, String> {
    if h.len() != delta.len() {
        return Err("lip_mix_f64: length mismatch".to_string());
    }
    if h.is_empty() {
        return Err("lip_mix_f64: empty input".to_string());
    }
    if !alpha.is_finite() || alpha < 0.0 || alpha > 1.0 {
        return Err("lip_mix_f64: alpha outside [0, 1]".to_string());
    }
    let nh_sq = norm_sq_f64(h);
    if nh_sq == 0.0 {
        return Err("lip_mix_f64: ||h|| is zero (or squared norm underflowed at denormal scale)".to_string());
    }
    let nh = nh_sq.sqrt();
    if alpha == 0.0 {
        return Ok(h.to_vec());
    }
    let nd_sq = norm_sq_f64(delta);
    if nd_sq == 0.0 {
        return Err("lip_mix_f64: ||delta|| is zero (or squared norm underflowed at denormal scale)".to_string());
    }
    let nd = nd_sq.sqrt();
    if alpha == 1.0 {
        return Ok(delta.iter().map(|&d| nh * d / nd).collect());
    }
    // Interior mix: u = (1 - alpha)*h + alpha*delta; result = ||h|| * u/||u||.
    let u: Vec<f64> = h
        .iter()
        .zip(delta.iter())
        .map(|(&hi, &di)| (1.0 - alpha) * hi + alpha * di)
        .collect();
    let nu_sq = norm_sq_f64(&u);
    if nu_sq == 0.0 {
        return Err("lip_mix_f64: mix is zero (antiparallel midpoint, e.g. h = -delta at alpha = 1/2)".to_string());
    }
    let nu = nu_sq.sqrt();
    Ok(u.iter().map(|&ui| (nh / nu) * ui).collect())
}

/// LIP slot mix, f32 (AI Mindmeld Eq. 1), same contract and fail-closed
/// conditions as lip_mix_f64, computed natively in f32. Property smoke tests
/// run at 1e-5 per advisory AIMM-ABSORB-EXEC-20261204-b52c7e19.
pub fn lip_mix_f32(h: &[f32], delta: &[f32], alpha: f32) -> Result<Vec<f32>, String> {
    if h.len() != delta.len() {
        return Err("lip_mix_f32: length mismatch".to_string());
    }
    if h.is_empty() {
        return Err("lip_mix_f32: empty input".to_string());
    }
    if !alpha.is_finite() || alpha < 0.0 || alpha > 1.0 {
        return Err("lip_mix_f32: alpha outside [0, 1]".to_string());
    }
    let nh_sq = norm_sq_f32(h);
    if nh_sq == 0.0 {
        return Err("lip_mix_f32: ||h|| is zero (or squared norm underflowed at denormal scale)".to_string());
    }
    let nh = nh_sq.sqrt();
    if alpha == 0.0 {
        return Ok(h.to_vec());
    }
    let nd_sq = norm_sq_f32(delta);
    if nd_sq == 0.0 {
        return Err("lip_mix_f32: ||delta|| is zero (or squared norm underflowed at denormal scale)".to_string());
    }
    let nd = nd_sq.sqrt();
    if alpha == 1.0 {
        return Ok(delta.iter().map(|&d| nh * d / nd).collect());
    }
    let u: Vec<f32> = h
        .iter()
        .zip(delta.iter())
        .map(|(&hi, &di)| (1.0 - alpha) * hi + alpha * di)
        .collect();
    let nu_sq = norm_sq_f32(&u);
    if nu_sq == 0.0 {
        return Err("lip_mix_f32: mix is zero (antiparallel midpoint, e.g. h = -delta at alpha = 1/2)".to_string());
    }
    let nu = nu_sq.sqrt();
    Ok(u.iter().map(|&ui| (nh / nu) * ui).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Naive independent reference for the interior path (advisory condition):
    /// plain textbook computation, deliberately not sharing helpers.
    fn naive_lip_mix_f64(h: &[f64], delta: &[f64], alpha: f64) -> Vec<f64> {
        let mut u = vec![0.0; h.len()];
        for i in 0..h.len() {
            u[i] = (1.0 - alpha) * h[i] + alpha * delta[i];
        }
        let nu: f64 = (u.iter().map(|x| x * x).sum::<f64>()).sqrt();
        let nh: f64 = (h.iter().map(|x| x * x).sum::<f64>()).sqrt();
        u.iter().map(|&ui| nh * ui / nu).collect()
    }

    fn norm_f64(x: &[f64]) -> f64 {
        (x.iter().map(|v| v * v).sum::<f64>()).sqrt()
    }

    #[test]
    fn norm_preservation_f64_at_1e_12() {
        // Key lemma (norm_lipMix): the connector may rotate but not rescale.
        let h: Vec<f64> = vec![3.0, -1.25, 0.5, 2.75, -0.125, 4.0];
        let d: Vec<f64> = vec![0.3, 1.7, -2.2, 0.9, 1.1, -0.6];
        for alpha in [0.1, 0.25, 0.5, 0.75, 0.9] {
            let out = lip_mix_f64(&h, &d, alpha).unwrap();
            let nh = norm_f64(&h);
            let no = norm_f64(&out);
            assert!(
                (no - nh).abs() < 1e-12 * nh,
                "alpha={}: ||out||={} ||h||={}",
                alpha,
                no,
                nh
            );
        }
    }

    #[test]
    fn norm_preservation_f32_smoke_at_1e_5() {
        let h: Vec<f32> = vec![3.0, -1.25, 0.5, 2.75, -0.125, 4.0];
        let d: Vec<f32> = vec![0.3, 1.7, -2.2, 0.9, 1.1, -0.6];
        for alpha in [0.1f32, 0.25, 0.5, 0.75, 0.9] {
            let out = lip_mix_f32(&h, &d, alpha).unwrap();
            let nh = (out.iter().map(|v: &f32| v * v).sum::<f32>()).sqrt();
            let nh0 = (h.iter().map(|v: &f32| v * v).sum::<f32>()).sqrt();
            assert!(
                (nh - nh0).abs() < 1e-5 * nh0,
                "alpha={}: ||out||={} ||h||={}",
                alpha,
                nh,
                nh0
            );
        }
    }

    #[test]
    fn alpha_zero_returns_h_exactly() {
        // Endpoint lemma (lipMix_left): alpha = 0 returns the untouched slot.
        let h: Vec<f64> = vec![1.5, -2.0, 0.25];
        let d: Vec<f64> = vec![-0.5, 1.0, 3.0];
        let out = lip_mix_f64(&h, &d, 0.0).unwrap();
        assert_eq!(out, h);
    }

    #[test]
    fn alpha_one_rescales_delta_to_h_norm() {
        // alpha = 1: result is ||h|| * delta/||delta||.
        let h: Vec<f64> = vec![0.0, 2.0]; // ||h|| = 2
        let d: Vec<f64> = vec![3.0, 4.0]; // unit dir = (0.6, 0.8)
        let out = lip_mix_f64(&h, &d, 1.0).unwrap();
        assert!((out[0] - 1.2).abs() < 1e-12);
        assert!((out[1] - 1.6).abs() < 1e-12);
    }

    #[test]
    fn naive_reference_comparison_f64() {
        // Advisory condition: kernel must agree with a naive textbook path.
        let h: Vec<f64> = vec![0.7, -1.3, 2.1, 0.05];
        let d: Vec<f64> = vec![1.4, 0.6, -0.9, 2.2];
        for alpha in [0.15, 0.5, 0.85] {
            let out = lip_mix_f64(&h, &d, alpha).unwrap();
            let ref_out = naive_lip_mix_f64(&h, &d, alpha);
            for i in 0..h.len() {
                assert!(
                    (out[i] - ref_out[i]).abs() < 1e-12 * (1.0 + ref_out[i].abs()),
                    "alpha={}: out[{}]={} ref={}",
                    alpha,
                    i,
                    out[i],
                    ref_out[i]
                );
            }
        }
    }

    #[test]
    fn fail_closed_length_mismatch() {
        assert!(lip_mix_f64(&[1.0], &[1.0, 2.0], 0.5).is_err());
        assert!(lip_mix_f32(&[1.0, 2.0], &[1.0], 0.5).is_err());
    }

    #[test]
    fn fail_closed_empty_input() {
        assert!(lip_mix_f64(&[], &[], 0.5).is_err());
        assert!(lip_mix_f32(&[], &[], 0.5).is_err());
    }

    #[test]
    fn fail_closed_alpha_out_of_bounds() {
        let h = [1.0, 0.0];
        let d = [0.0, 1.0];
        assert!(lip_mix_f64(&h, &d, -0.1).is_err());
        assert!(lip_mix_f64(&h, &d, 1.1).is_err());
        assert!(lip_mix_f64(&h, &d, f64::NAN).is_err());
        assert!(lip_mix_f64(&h, &d, f64::INFINITY).is_err());
        let h32 = [1.0f32, 0.0f32];
        let d32 = [0.0f32, 1.0f32];
        assert!(lip_mix_f32(&h32, &d32, -0.1f32).is_err());
        assert!(lip_mix_f32(&h32, &d32, 1.1f32).is_err());
    }

    #[test]
    fn fail_closed_zero_h_norm() {
        assert!(lip_mix_f64(&[0.0, 0.0], &[1.0, 0.0], 0.5).is_err());
        assert!(lip_mix_f32(&[0.0, 0.0], &[1.0, 0.0], 0.5).is_err());
    }

    #[test]
    fn fail_closed_zero_delta_norm() {
        // Interior alphas require a nonzero specialist signal.
        assert!(lip_mix_f64(&[1.0, 0.0], &[0.0, 0.0], 0.5).is_err());
        assert!(lip_mix_f32(&[1.0, 0.0], &[0.0, 0.0], 0.5).is_err());
    }

    #[test]
    fn fail_closed_antiparallel_midpoint() {
        // h = -delta with alpha = 1/2: the mix vanishes (Kimi's degenerate case).
        assert!(lip_mix_f64(&[1.0, 0.0], &[-1.0, 0.0], 0.5).is_err());
        assert!(lip_mix_f32(&[1.0, 0.0], &[-1.0, 0.0], 0.5).is_err());
    }

    #[test]
    fn fail_closed_denormal_scale_inputs() {
        // Squared norms underflow to zero at denormal scale: fail closed
        // rather than emitting a zero-division or garbage.
        let tiny = f64::MIN_POSITIVE; // ~2.2e-308, squares underflow to 0.0
        assert!(lip_mix_f64(&[tiny, tiny], &[tiny, tiny], 0.5).is_err());
        let tiny32 = f32::MIN_POSITIVE;
        assert!(lip_mix_f32(&[tiny32, tiny32], &[tiny32, tiny32], 0.5).is_err());
    }

    #[test]
    fn bit_exact_determinism_replay() {
        let h: Vec<f64> = (1..=64).map(|i| i as f64 * 0.125 - 4.0).collect();
        let d: Vec<f64> = (1..=64).map(|i| (i as f64 * 0.5 - 16.0) * 0.3).collect();
        let r1 = lip_mix_f64(&h, &d, 0.3).unwrap();
        let r2 = lip_mix_f64(&h, &d, 0.3).unwrap();
        for i in 0..r1.len() {
            assert_eq!(r1[i].to_bits(), r2[i].to_bits());
        }
    }

    #[test]
    fn contract_id_shapes() {
        assert_eq!(
            ContractId::lip_mix_f64().as_string(),
            "szl-verified-frontier/lip_mix_f64:v1"
        );
        assert_eq!(
            ContractId::lip_mix_f32().as_string(),
            "szl-verified-frontier/lip_mix_f32:v1"
        );
        assert_eq!(FP_MODE_LIP_MIX, "strict-left-to-right/no-simd/no-fma");
    }
}
