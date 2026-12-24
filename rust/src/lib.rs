//! Contract-spine skeleton (Phase 0, PROPOSE-ONLY).
//!
//! Nothing here is certified. The Phase 1 gate turns this skeleton into a
//! checked contract: deterministic replay, toolchain receipt, proof check.

/// Namespace for every contract in this repo.
pub const CONTRACT_NAMESPACE: &str = "szl-verified-frontier";

/// Versioned contract identifier: namespace/kernel:vN.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ContractId {
    pub namespace: String,
    pub kernel: String,
    pub version: u32,
}

impl ContractId {
    /// The Phase 1 baseline kernel: deterministic f64 dot product.
    pub fn dot_f64() -> Self {
        Self {
            namespace: CONTRACT_NAMESPACE.to_string(),
            kernel: "dot_f64".to_string(),
            version: 1,
        }
    }

    pub fn as_string(&self) -> String {
        format!("{}/{}:v{}", self.namespace, self.kernel, self.version)
    }
}

/// Floating-point mode contract: strict left-to-right summation, no SIMD,
/// no FMA contraction. Pinned so replay is bit-reproducible on one backend.
pub const FP_MODE_DOT_F64: &str = "f64/strict-left-to-right/no-simd/no-fma";

/// Deterministic f64 dot product. Phase 1 wires this to the receipt emitter
/// and the repeated-run comparison gate.
pub fn dot_f64(a: &[f64], b: &[f64]) -> Result<f64, String> {
    if a.len() != b.len() {
        return Err("length mismatch".to_string());
    }
    let mut acc: f64 = 0.0;
    for i in 0..a.len() {
        acc += a[i] * b[i];
    }
    Ok(acc)
}

/// Execution witness emitted by every kernel run (schema: receipt v1).
/// Phase 1 adds input hashes, toolchain pinning, and the chain to the
/// prior receipt; the fields below are the stable core.
#[derive(Debug, Clone)]
pub struct ExecutionWitness {
    pub contract: String,
    pub fp_mode: String,
    pub backend: String,
    pub result: f64,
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

    #[test]
    fn contract_id_shape() {
        assert_eq!(ContractId::dot_f64().as_string(), "szl-verified-frontier/dot_f64:v1");
    }
}

pub mod lip;
pub mod lip_write;
pub mod receipt;
pub mod tmm;
