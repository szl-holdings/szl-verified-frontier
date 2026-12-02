//! Structural-safety proof-of-concept for `dot_f64` (Creusot 0.15.0).
//!
//! CLAIM BOUNDARY (ruling KIMI-MASSCOMP-20261202-d90f3b): structural safety
//! only - loop bounds stay in range under the equal-length precondition, and
//! the wrapper fails closed on length mismatch. NO numerical accuracy claim,
//! NO FP-faithfulness claim (staged, unclaimed). Mirrors
//! rust/src/lib.rs::dot_f64, contract szl-verified-frontier/dot_f64:v1,
//! FP_MODE_DOT_F64 = f64/strict-left-to-right/no-simd/no-fma.

use creusot_contracts::*;

/// The verified kernel loop: with equal-length inputs, every index access is
/// in bounds (i <= a.len(), a.len() == b.len()). The value of `acc` is NOT
/// claimed numerically correct in this PoC.
#[requires(a.len() == b.len())]
pub fn dot_f64_inner(a: &[f64], b: &[f64]) -> f64 {
    let mut acc: f64 = 0.0;
    let mut i: usize = 0;
    #[invariant(bound, i <= a.len())]
    #[invariant(lens, a.len() == b.len())]
    while i < a.len() {
        acc += a[i] * b[i];
        i += 1;
    }
    acc
}

/// Public shape mirrors the repo kernel (Result wrapper, fail-closed on
/// length mismatch). The wrapper itself carries no creusot contract in this
/// PoC; the verified target is the kernel loop above.
pub fn dot_f64(a: &[f64], b: &[f64]) -> Result<f64, String> {
    if a.len() != b.len() {
        return Err("length mismatch".to_string());
    }
    Ok(dot_f64_inner(a, b))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dot_f64_known_value() {
        let got = dot_f64(&[1.0, 2.0, 3.0], &[4.0, 5.0, 6.0]).unwrap();
        assert_eq!(got, 32.0);
    }

    #[test]
    fn dot_f64_deterministic_replay() {
        let a: Vec<f64> = (1..=64).map(|i| i as f64 * 0.25).collect();
        let b: Vec<f64> = (1..=64).map(|i| (i as f64 * 0.5) - 16.0).collect();
        let r1 = dot_f64(&a, &b).unwrap();
        let r2 = dot_f64(&a, &b).unwrap();
        assert_eq!(r1.to_bits(), r2.to_bits());
    }

    #[test]
    fn dot_f64_length_mismatch_fails_closed() {
        assert!(dot_f64(&[1.0], &[1.0, 2.0]).is_err());
    }
}
