# STUDY: Automatic Certified Differentiation in Lean (absorb lap 2026-12-03)

## Leader card

- **Paper**: "Automatic Certified Differentiation in Lean", Ramy Shahin,
  arXiv:2610.36396v1, 2026-10-26 (DATAMOD 2026 preprint).
  https://arxiv.org/abs/2610.36396
- **Core method**: AD given f and input x produces the derivative value
  f'(x) together with (1) a machine-checkable certificate of
  correctness, (2) an explicit validity domain Prop, and (3) the
  certificate is composed step-wise from EXISTING mathlib derivative
  theorems only - no bespoke rules, no metaprogramming in the trusted
  base. A theorem index scales composition to large derivations.

## Sweep receipts (2026-12-03)

- arXiv sweep: certified differentiation (absorb), SciLean (REJECT -
  ours idioms), FloatSpec/FLoPS (DECLINE - sibling lane active on
  lean-floatlib), acoucalc / Acoustipy / acoustic-mcp (TMM tooling
  leaders; JCA inverse identification already partially absorbed,
  inverse rung deferred).
- Kimi Pro ranking (kimi-k3.1-pro:cloud via device ollama, think:false,
  36.0s, 2200 evals, receipt kimi_vf_absorb_ask_receipt_20261203.json):
  certified sensitivity of the TMM band response = absorb #1 of 5.

## What we absorb NOW (this rung, lean-mathlib/Sensitivity.lean)

1. **Composition-only derivative certificate** (Shahin method):
   hasDerivAt_propagation is composed from mathlib's
   hasDerivAt_exp_smul_const over the R-to-C algebra smul; no bespoke
   rules. Nobody in acoustic TMM ships proof-carrying gradients.
2. **Explicit validity domain**: every certificate states its domain
   (here global: entire in thickness; the resonance poles only enter
   at the full-response rung, deferred).
3. **Machine-checked Lipschitz constant**: propagation_sensitivity
   bounds the response movement by k|delta| via the segment MVT with
   the unit-modulus bound (abs_propagation_eq_one). Both delta signs
   closed, no sorry (CI sorry-gate added).
4. **Estate composition**: propagation_within_tolerance composes the
   bound with the WithinAbsR / tolR (df/2) tolerance face of
   Mathlib.lean, so the certificate plugs directly into the
   coffee_tmm_1d:v1 band contract.

## What we DEFER (queued next rungs)

- Full Frechet derivative of the TMM chain over the layer-parameter
  vector (product/concat composition theorems) - consumed by inverse
  design / Acoustipy-style JCA identification.
- Shahin's theorem-indexing infrastructure - revisit when the estate
  certificate library exceeds ~10 derivative lemmas.

## Relation to estate

- Composes with lean-mathlib plane (Mathlib.lean band face) and the
  Phase-1 integer plane (lean/ + omega).
- Receipts: receipts/lean-certified-sensitivity-20261203.json;
  device edge-debug vf3_*.json grep receipts; republished to HF
  wave-logs mesh/2026-12-03/ouroboros/certified-sensitivity-absorb/.
