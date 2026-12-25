# SZL World-Model Identifiability Contract (Quartet Lean Leg)

**Status: RESEARCH CONTRACT, PROOF OWED. No SZL theorem, qualified model, or planning deployment is claimed.**

## Source and scope

Klindt, LeCun and Balestriero, [When Does LeJEPA Learn a World Model?, v2](https://arxiv.org/abs/2605.26379v2) (NeurIPS 2026 camera-ready), sections 3–5, 7 and Appendix G. The authors report Lean verification with explicitly axiomatized background facts. Their result is not an SZL proof.

## Proposed SZL contract

Separate the mathematical reference problem from the empirical JEPA architecture.

- **C1 — reference identifiability.** Use independent standard-normal latent coordinates, an isotropic stationary OU transition with scalar correlation strictly between zero and one, independent Gaussian innovation, and observation/encoder composition with the same output and latent dimensions. Require an observation map invertible on the latent support up to a null set, with measurable inverse (or explicitly establish equivalent information-preservation/realizability); constant or many-to-one observations are excluded. The formal reference is the population minimization of `E[||h(z')-h(z)||²]` over measurable `h=f∘g` with `h(z) ∼ N(0,I)` and finite second moment. There is no learned predictor, finite penalty weight, stop-gradient or target-network optimization in this reference formulation; empirical variants must record those independently. Assume the feasible orthogonal solution is realizable. The reference result identifies the latent coordinates up to an orthogonal transformation. An arbitrary transition matrix, learned predictor, mismatched dimension, finite-batch penalty, or approximate optimum is not automatically covered.
- **C2 — uniqueness.** Formalize the paper's restricted stationary independent-coordinate additive-noise diffusion setting and the regularity and spectral premises in the converse proof. Do not generalize the conclusion to all additive stochastic processes.
- **C3 — planning equivalence.** For a fixed finite horizon T, specify an action set, initial state, action-conditioned Markov kernel, admissible policy class, stage and terminal costs. Under an orthogonal invertible coordinate map and exactly pushed-forward dynamics, policies and costs, compare the expected accumulated costs and minima in both coordinate systems. This is a value-equivalence statement, not a distance-ranking guarantee. Alignment alone does not identify action-conditioned dynamics. The paper's coordinate equivalence does not imply a learned controller is optimal or safe.

### Bounded C3 evidence (general claim still owed)

[Planning.lean](../lean/SzlVerifiedFrontier/Planning.lean) proves `value_transport` and
`minimum_transport` for a fresh fair bit at each step, exact rational costs and a
common index of admissible deterministic policies. Both transitions must commute
with the state map for the same bit. Actions, stage costs and terminal costs must
agree at corresponding states. Induction preserves each policy's expected cost
and consequently every attained minimum, without assuming a minimizer exists.
This does not establish identifiability, general kernel transport or controller quality.

Run `cd lean && lake build` for the kernel examples and axiom lists
(`propext`, `Classical.choice`, `Quot.sound` for each theorem). From the repository
root, run [the differential check](../tests/differential/differential_planning.py)
with `python -S tests/differential/differential_planning.py`. It enumerates all fair-bit
paths for a separate two-state fixture in Python and asks Lean to check 20 exact
expectations across horizons 0–4. This shares the Lean kernel and grants no
independent proof admission.

## Empirical evidence leg (historical, December 18 report)

| Rung | Config | Reported mean linear-probe R² | Reported verdict |
| --- | --- | --- | --- |
| R1 | var-hinge only | -3.44 | FAIL |
| R2 | isotropic Gaussian reg w=1.0, 3k steps | 0.676 | FAIL |
| R3 | reg w=0.5, 8k steps | 0.642 | FAIL |
| R4 | gradient through target, 8k steps | 0.675 | FAIL |
| R5 | 50k steps, cosine to 1e-5 | Not verified in this review | UNKNOWN |

The historical values above are reported, not independently replayed in this review. The causal explanations are hypotheses, not established by a single score. Rung results are empirical probes of a related objective, not proofs of C1–C3. A predictor-bearing variant needs separate baseline comparison and evidence.

## Proof and measurement admission (owed)

1. Pin a source/edition, assumptions, latent dimension, distribution, transition, observation map, objective and theorem statements. Encode the formal premises in Lean 4 + mathlib in `lean/SzlWorldModel.lean`.
2. Inventory all axioms and theorem dependencies; no `sorry` on main. Verify exact proof artifacts independently before changing a wiring flag.
3. Preregister train/eval seeds, held-out pairs, no-predictor reference vs predictor variant, alignment gap, covariance error, orthogonal Procrustes residual, and held-out linear-probe R². Record uncertainty and collapsed/identity/random controls. Report missing or incomplete lanes as UNKNOWN.
4. For synthetic planning only, require independently verified transition equivalence and cost transformation, held-out policy comparison, regret and abstention; do not promote empirical results to a proof or operational control claim.
5. Bind code, input and output hashes plus runtime and replay receipts. The `szl-receipt` Lean flag remains false until an admitted proof artifact exists. No training or provider launch is authorized by this document.

Historical receipt pointer: wave-logs mesh/2026-12-18/ouroboros/lap130-jepa-rung/ (R1-R5 prereg; exact revision and replay still required).
