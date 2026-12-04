# Study card: AI-Mindmeld / Latent Interconnect Protocol (LIP)

Leader: Polymathic AI, "AI-Mindmeld: AI Mindmeld: Latent Interconnect
Protocol" (arXiv:2610.30215), repo PolymathicAI/AI-Mindmeld (v1.1.0),
paper https://polymathic-ai.org/papers/aimm.pdf. Lap date: 2026-12-03.

## What the leader does

Frozen specialists (vision encoders, protein structure models like
ESM-C, numeric heads) are wired into a frozen LLM through small
trained connectors that WRITE specialist embeddings into the LLM
residual stream at dedicated slot tokens and layers. The paper's core
result: modest-accuracy 2B-parameter models beat 8B baselines on
vision-language and protein tasks when the LLM can read the
specialist's latent state through these writes. Repo ships data,
training, evaluation and inference code (PyTorch + their connector
implementation).

## The write rule interp_v1 (absorbed)

From src/latent_interconnect/writes/rule.py, exact read:

u = h/|h|, v = delta/|delta|, m = (1 - alpha) u + alpha v,
h' = |h| * m/|m|, EPS = 1e-6 clamps on all norms, math promoted to
float32 in promote_types(dtype, f32).

Design intent (paper section 4): the write PRESERVES the slot norm
|h| (does not blow up the residual stream), rotates the slot toward
the specialist direction v by the interpolation coefficient alpha,
and degrades gracefully: alpha = 0 leaves the slot alone, alpha = 1
replaces direction with the specialist's, h = 0 gives 0.

## Honesty findings (our study, not the leader's claims)

1. The docstring claims "h = 0 gives 0", but the EPS code at h = 0
   with alpha > 0 actually outputs EPS * unit(delta) (norm EPS, not
   0). The claim only holds in exact arithmetic (unit 0 = 0 by the
   group convention), which is what our Lean module certifies.
2. At the exact antipodal singularity u = -v, alpha = 1/2, the
   clamped m/|m| maps to the ZERO vector, breaking norm preservation
   by construction there.
3. No sensitivity analysis ships with the repo; the write is used as
   an opaque differentiable op. Our absorb adds the certified
   sensitivity faces the leader omits.

Both deviations are pinned, not hidden: rust/src/lip_write.rs tests
h_zero_disclosed_eps_deviation and exact_antipodal_singularity_pinned,
and the 41-case differential corpus
(tests/differential/differential_lip_write.py) is DIFF_GREEN with the
f32-vs-f64 gap measured at 1.61e-07.

## Org survey (cherry-pick verdicts)

Polymathic AI repos surveyed: AI-Mindmeld (ABSORB this lap), the_well
(15TB physics ML dataset, monitor), agent-rosetta (agent protocol
translation, decline this lap), AION (watch), MIMIC (watch), walrus
(watch), AstroCLIP (watch), multiple_physics_pretraining (watch),
xVal (absorbed conceptually in earlier estate numerics). Only
AI-Mindmeld's write rule made the cut: it is small, self-contained,
algorithmically interesting, and sits exactly on the estate's
certified-sensitivity axis (Lean ideal + Rust reference + Python
oracle + differential).

## Absorb verdicts (Kimi Pro advisory, binding re-ask nonce
OUROBOROS-LIP-ABSORB-REREAD-20261203-9b4d1a, receipts
edge-debug/kimi_lip_absorb_receipt_20261203.json; advisory only,
never gating)

- R2 Rust differential (FIRST): DONE, green. 12 new unit tests
  (22 total pass), lip_dump bit-exact dump protocol, 41-case
  differential vs the vendored official reference: 41/41 matches,
  max fused deviation 4.44e-16, f32 gap 1.61e-07.
- R1 Lean ideal rule: DONE, green, axiom-clean. Pure normed-space
  restatement: unit, lipMix, lipWrite as noncomputable defs; norm
  preservation, alpha = 0 / alpha = 1 identities, h = 0 collapse,
  delta = 0 identity, multiplicative SAFE 4-factor sensitivity in
  delta and in alpha on explicit nonzero domains. Axiom audit:
  [propext, Classical.choice, Quot.sound], no sorryAx.
- R3 TMM bridge (versioned schema + composition theorem: TMM
  sensitivity -> standardization -> affine connector -> interp_v1
  write sensitivity): DEFERRED to the next rung, per the advisory.
- R5 Salad: narrow conformance + differential container lane only,
  not the full Gemma/ESM-C quickstart. This lap's Salad group is
  isolated, pinned, fail-closed.
- R4 registry/showcase card: partial (this study card + receipt);
  the szl-mesh connector card rides the R3 rung.

## FLOAT GAP (labelled, per the advisory)

The Lean module certifies the IDEAL real-number rule; the EPS
float code deviates on the singular set (h = 0, antipodal alpha =
1/2, sub-EPS norms). A certified real-number theorem plus a float
differential is NOT a certified float theorem. The Rust/Python
corpus pins the deviations; the Lean module documents them in its
FLOAT GAP section. No uniform sensitivity constant is claimed
across all inputs; both sensitivity theorems carry explicit nonzero
domains (r, mu lower bounds).
