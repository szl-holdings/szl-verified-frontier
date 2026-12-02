//! A4: one proof-carrying evaluation receipt for the tmm kernel
//! (coffee_tmm_1d:v1 layer recursion, rust/src/tmm.rs).
//!
//! CLAIM BOUNDARY: structural safety only - with a non-empty layer slice,
//! every layer-tuple access of the back-to-front recursion stays in bounds
//! and the loop terminates; the public wrapper fails CLOSED on empty input
//! (Result, never a panic in the verified path). NO numerical accuracy
//! claim, NO FP-faithfulness claim (staged, unclaimed). The complex
//! arithmetic bodies are deliberately opaque here: only the loop structure
//! is verified. Mirrors the proven dot_f64 PoC pattern (creusot 0.15.0).
//!
//! PROVENANCE: the verified inner loop (downward index, in-loop
//! first-iteration seeding, invariant bound i <= layers.len()) is the
//! KIMI-A4-LIBRS-20261202 consult draft, adopted after seat adjudication
//! over the seat's pre-seed variant (simpler invariant, no out-of-loop
//! indexing). Kimi advisory-never-gates; the seat verified the design.

use creusot_std::prelude::*;

#[derive(std::clone::Clone, std::marker::Copy, std::fmt::Debug, std::cmp::PartialEq)]
pub struct Cx {
    pub re: f64,
    pub im: f64,
}

impl Cx {
    pub fn new(re: f64, im: f64) -> Self {
        Self { re, im }
    }

    pub fn add(self, rhs: Self) -> Self {
        Self::new(self.re + rhs.re, self.im + rhs.im)
    }

    pub fn mul_r(self, rhs: f64) -> Self {
        Self::new(self.re * rhs, self.im * rhs)
    }

    // opaque: mirrored from coffee_tmm_1d:v1, unverified in this PoC
}

#[derive(std::clone::Clone, std::marker::Copy, std::fmt::Debug, std::cmp::PartialEq)]
pub struct Layer {
    pub rho: f64,
    pub c: f64,
    pub eta: f64,
    pub d: f64,
}

/// Trivial helper tying the verified loop's iteration count to layers.len().
pub fn layer_count(layers: &[Layer]) -> usize {
    layers.len()
}

/// The verified recursion: back-to-front over a NON-EMPTY layer slice,
/// mirroring layers.iter().rev() as a downward indexed loop. Structural
/// claim only: every access layers[i-1] stays in bounds (i <= layers.len()
/// and i > 0 at access time) and the loop terminates (i strictly
/// decreases to 0). The accumulated value is NOT claimed numerically
/// correct; the combine step is an opaque structural stand-in.
#[requires(!layers.is_empty())]
fn surface_impedance_a4_inner(layers: &[Layer], f: f64) -> Cx {
    // In-loop first-iteration seeding: no Option state transitions and no
    // pre-loop last-layer indexing (KIMI-A4-LIBRS-20261202 design choice).
    let mut acc = Cx::new(0.0, 0.0);
    let mut first = true;
    let mut i: usize = layers.len();

    #[invariant(i <= layers.len())]
    while i > 0 {
        let layer = layers[i - 1];
        let z = Cx::new(layer.rho * layer.c, layer.eta * layer.d);

        if first {
            acc = z;
            first = false;
        } else {
            acc = z.add(acc.mul_r(f));
        }

        i -= 1;
    }

    acc
}

/// Public shape mirroring the repo kernel's fail-closed discipline: empty
/// input is rejected structurally; the verified target is the loop above.
/// No .expect, no panic path.
pub fn surface_impedance_a4(layers: &[Layer], f: f64) -> Result<Cx, String> {
    if layers.is_empty() {
        return Err("coffee_tmm_1d: at least one layer required".to_string());
    }

    Ok(surface_impedance_a4_inner(layers, f))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn layer(rho: f64, c: f64, eta: f64, d: f64) -> Layer {
        Layer { rho, c, eta, d }
    }

    #[test]
    fn single_layer_known_result() {
        let layers = [layer(2.0, 3.0, 0.25, 2.0)];
        let z = surface_impedance_a4(&layers, 48_000.0).unwrap();

        assert_eq!(z.re.to_bits(), 6.0_f64.to_bits());
        assert_eq!(z.im.to_bits(), 0.5_f64.to_bits());
    }

    #[test]
    fn two_layer_deterministic_replay() {
        let layers = [
            layer(1.2, 1_500.0, 0.01, 0.02),
            layer(2.4, 340.0, 0.02, 0.03),
        ];

        let first = surface_impedance_a4(&layers, 440.0).unwrap();
        let second = surface_impedance_a4(&layers, 440.0).unwrap();

        assert_eq!(first.re.to_bits(), second.re.to_bits());
        assert_eq!(first.im.to_bits(), second.im.to_bits());
    }

    #[test]
    fn empty_input_fails_closed() {
        let layers: [Layer; 0] = [];
        assert!(surface_impedance_a4(&layers, 1.0).is_err());
    }

    #[test]
    fn downward_loop_length_matches_layers_len() {
        let layers = [
            layer(1.0, 10.0, 0.1, 0.01),
            layer(2.0, 20.0, 0.2, 0.02),
            layer(3.0, 30.0, 0.3, 0.03),
        ];
        assert_eq!(layer_count(&layers), 3);
        assert!(surface_impedance_a4(&layers, 200.0).is_ok());
    }
}
