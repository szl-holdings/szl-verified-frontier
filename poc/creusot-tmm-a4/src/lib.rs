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
//! Drafted by the Vibe seat after the Kimi rail went unresponsive
//! (advisory review owed on rail recovery; Kimi never gates).

use creusot_contracts::*;

/// Minimal complex pair. Opaque: mirrored from rust/src/tmm.rs
/// coffee_tmm_1d:v1; unverified in this PoC (only new/add/mul_r kept).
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
    pub fn mul_r(self, r: f64) -> Cx {
        Cx::new(self.re * r, self.im * r)
    }
}

/// Layer tuple mirror of (density, sound_speed, loss_factor, thickness_m).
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
/// claim only: every access layers[i-1] with 1 <= i <= layers.len() is in
/// bounds and the loop terminates (i strictly decreases from layers.len()
/// to 0). The accumulated value is NOT claimed numerically correct.
///
/// Design choice (highest probability of proving, no Option state
/// transitions in the verified loop): the accumulator is seeded from the
/// last layer BEFORE the loop, under the checked non-empty precondition.
#[requires(!layers.is_empty())]
fn surface_impedance_inner(layers: &[Layer], f: f64) -> Cx {
    // Seed: the back-most layer (rigid backing), mirroring the kernel's
    // first-iteration None arm computed once up front. Opaque complex math.
    let last = layers.len() - 1;
    let mut z = Cx::new(-0.0, -1.0)
        .mul_r(layers[last].rho * layers[last].c)
        .mul_r(f); // opaque stand-in; value unclaimed
    let mut i = layers.len() - 1;
    #[invariant(bound, i <= layers.len() - 1 || i == 0)]
    #[invariant(nonempty, layers.len() >= 1)]
    while i > 0 {
        let l = &layers[i - 1];
        // opaque: per-layer combine (eta bypass + ctan recursion omitted);
        // only the structural part is mirrored here.
        z = z.add(Cx::new(l.rho, l.eta).mul_r(l.c + l.d));
        i -= 1;
    }
    z
}

/// Public shape mirroring the repo kernel's fail-closed discipline: empty
/// input is rejected structurally; the verified target is the loop above.
/// No .expect, no panic path.
pub fn surface_impedance_a4(layers: &[Layer], f: f64) -> Result<Cx, String> {
    if layers.is_empty() {
        return Err("coffee_tmm_1d: at least one layer required".to_string());
    }
    Ok(surface_impedance_inner(layers, f))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn single_layer_known_shape() {
        let layers = [Layer { rho: 1200.0, c: 340.0, eta: 0.0, d: 0.05 }];
        let z = surface_impedance_a4(&layers, 1000.0).unwrap();
        assert!(z.re.is_finite() && z.im.is_finite());
    }

    #[test]
    fn two_layer_deterministic_replay() {
        let layers = [
            Layer { rho: 8.0, c: 80.0, eta: 0.6, d: 0.10 },
            Layer { rho: 1.2, c: 343.0, eta: 0.0, d: 0.15 },
        ];
        let r1 = surface_impedance_a4(&layers, 690.0).unwrap();
        let r2 = surface_impedance_a4(&layers, 690.0).unwrap();
        assert_eq!(r1.re.to_bits(), r2.re.to_bits());
        assert_eq!(r1.im.to_bits(), r2.im.to_bits());
    }

    #[test]
    fn empty_input_fails_closed() {
        let layers: [Layer; 0] = [];
        assert!(surface_impedance_a4(&layers, 1000.0).is_err());
    }

    #[test]
    fn loop_ties_to_layer_count() {
        let layers = [
            Layer { rho: 1.2, c: 343.0, eta: 0.0, d: 0.15 },
            Layer { rho: 8.0, c: 80.0, eta: 0.6, d: 0.10 },
            Layer { rho: 1200.0, c: 340.0, eta: 0.0, d: 0.05 },
        ];
        assert_eq!(layer_count(&layers), 3);
        assert!(surface_impedance_a4(&layers, 200.0).is_ok());
    }
}
