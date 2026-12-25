# Ouroboros Verification Loop (OVL)

**Status: PROPOSED DESIGN; independent proof rails and receipts not yet admitted.** The earlier LAP131 design records a proposed Rocq leg; no checker success or operational permission follows from that proposal.

## Purpose

Reduce reliance on a single proof implementation, beginning with the scoped world-model contract. Distinct checkers can share code, assumptions, translations or library trust. Do not claim that multiple green checkers remove all common-mode failure.

## Candidate rails and acceptance

1. **Lean reference kernel:** build the exact theorem on a pinned Lean/mathlib toolchain, capture declaration and source hashes, enumerate axioms and dependencies, and reject `sorryAx`. An existing CI job name is not evidence for the new theorem.
2. **Lean4Lean:** [Carneiro, v3](https://arxiv.org/abs/2403.14064v3) describes a separate Lean implementation of the typechecker and partial metatheoretic verification. Pin its version, compile it, check the actual exported theorem and record unsupported constructs, shared dependencies and trust assumptions.
3. **Dedukti/lambdapi:** [Blanqui and Vaishnav](https://arxiv.org/abs/2609.24604) describe translation for a substantial supported subset of Lean. Only admit a supported, exact exported declaration with translation correctness evidence and a pinned checker. An unsupported translation must remain UNKNOWN; a checker pass alone cannot establish equivalence of the translated and original theorems.
4. **Rocq dual proof:** separately encode the same mathematical statement and assumptions, prove it, record the Rocq dependency/axiom set, and independently review statement equivalence. Different syntax or kernel does not alone establish an equivalent result.

## Information-theory candidate

Evaluate LeanInfoTheory as a candidate dependency after independently verifying its source, license, immutable release, toolchain compatibility and available declarations. For the discrete setting, study entropy, data processing and Fano-style bounds. An extension to continuous variables or finite-sample linear-probe measurements requires distinct assumptions and proof obligations; do not equate an empirical R² with mutual information or a theorem.

## Build-out and receipt gates

1. Implement a minimal exact Lean theorem and proof gate before adding other checker jobs.
2. Qualify Lean4Lean on admitted and intentionally malformed synthetic fixtures.
3. Qualify the translation path and Dedukti checker with equivalence controls and unsupported-input rejection.
4. Add per-theorem Rocq dual proofs with independent statement review.

Each receipt records theorem identity, statement/axiom manifest, exact source and toolchain hashes, verifier identity, verdict, error or unsupported status, and reproducible output. The loop closes only for the exact theorem and required rails. Missing, contradicted or unsupported evidence remains HOLD/UNKNOWN. The `lean` and `coq` wiring flags must not change based on design documents alone.

Proposed receipt directory: wave-logs mesh/<date>/ouroboros/ovl-<theorem>/ (not a claim that receipts exist).
