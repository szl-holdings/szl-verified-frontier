# SZL World-Model Identifiability Contract (Quartet Lean Leg)

**Status: CONTRACT SPECIFIED, PROOF OWED. Rung receipts R1-R5 are the empirical evidence leg; the Lean formalization is the proof leg. No theorem is claimed proven here.**

## Source

"When Does LeJEPA Learn a World Model?" — Klindt, LeCun, Balestriero (NeurIPS 2026, arXiv:2605.26379).

## The contract the SZL JEPA world model must satisfy

Let the world have latents `z_t` evolving under a **stationary additive-noise transition** `z_{t+1} = A z_t + ε_t` with Gaussian noise, observed through a fixed nonlinear map `x_t = g(z_t)`. Let the JEPA objective be exactly **two losses**: alignment `||p(f(x_t)) - f(x_{t+1})||²` plus a **Gaussian regularization** that pushes the embedding law toward `N(0, I)`.

**C1 (Identifiability).** At the objective's optimum, the encoder linearly recovers the world's latent variables from nonlinear observations (linear identifiability): there exists an invertible linear map from embeddings to latent coordinates.

**C2 (Uniqueness).** Among stationary additive-noisise worlds, the Gaussian is the unique latent distribution for which C1 holds.

**C3 (Planning).** Linear, orthogonal identifiability enables optimal latent-space planning: predicted goal distance ranks real outcomes.

## Empirical evidence leg (measured, honest)

| Rung | Config | Mean linear-probe R² | Verdict |
| --- | --- | --- | --- |
| R1 | var-hinge only (not LeJEPA's regularizer) | -3.44 | FAIL (rotational collapse) |
| R2 | isotropic Gaussian reg w=1.0, 3k steps | 0.676 | FAIL |
| R3 | reg w=0.5, 8k steps | 0.642 | FAIL (reg too low) |
| R4 | gradient through target, 8k steps | 0.675 | FAIL (plateau is optimization-scale) |
| R5 | 50k steps, cosine to 1e-5 | (in flight) | - |

The rungs measure the SAME contract the Lean leg will prove: R1's collapse falsified a naive regularizer; R2-R5 measure how far SGD reaches toward the C1 optimum at estate-compute scale. FAIL is reported as FAIL.

## Proof program (owed)

1. Formalize C1-C3 in Lean 4 + mathlib in `lean/SzlWorldModel.lean` (definitions first, then theorem statements, then proofs).
2. No `sorry` admitted on main; draft branches carry explicit PROOF OWED markers.
3. The `szl-receipt` wiring `lean` flag flips only after the Lean artifact exists (proof first).

Receipts: wave-logs mesh/2026-12-18/ouroboros/lap130-jepa-rung/ (R1-R5, prereg).
