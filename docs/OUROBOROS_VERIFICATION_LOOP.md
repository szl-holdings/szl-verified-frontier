# Ouroboros Verification Loop (OVL)

**Status: DESIGN RULED (Kimi SZL-KIMI-LAP131-2F8C verdict A), BUILD-OUT ORDERED. Owner approved Coq/Rocq inclusion 2026-12-18.**

## Purpose

Every estate Lean proof - starting with the world-model identifiability contract (PR #64) - is verified on multiple independent rails, so no single kernel bug can counterfeit a proof. The loop closes when a theorem passes all rails and the receipts land in wave-logs.

## The four rails

1. **Lean reference kernel** (C++): the standard CI path. Already green on szl-verified-frontier (lean-ci, lean-mathlib-ci, creusot-tmm-a4, passatk-ci).
2. **Lean4Lean external checker**: the first complete external typechecker for Lean 4 (Carneiro, TYPES 2025 / CPP 2026, arXiv:2403.14064), written in Lean, checks all of mathlib at 20-50% overhead, tracked on the Lean Kernel Arena (98 soundness + 143 completeness tests green), already caught one upstream soundness bug. HONEST CAVEAT: derived from the C++ kernel, so partially independent; its metatheory leg (proofs about the kernel) is the long-term value.
3. **Dedukti/lambdapi re-check**: translate Lean proofs via Lean4Less (Lean to Lean-minus) then lean2dk (Lean-minus to Dedukti, arXiv:2609.24604) and re-check in the lambda-Pi-calculus modulo rewriting - a different kernel, different implementation, different logical foundation. Fully independent; translator is in progress (EuroProofNet WG1).
4. **Coq/Rocq dual proof**: restate and prove the same contract statements in Rocq (different logic - CIC, different kernel, heaviest labor, strongest independence). Per-theorem, last, per ruling A.

## The information-theory math leg

**LeanInfoTheory** (EPFL MIL, Apache-2.0, v0.1.0 Sept 2026 / v0.3.0, arXiv:2612.03923): finite discrete information theory in Lean 4 + mathlib - entropy, mutual information, KL divergence, channels, Markov chains, data processing, Fano inequalities, sufficient statistics. 601 declarations, 31 modules, Zenodo-archived, toolchain-fixed at mathlib v4.33.1.

Absorption: the world-model identifiability contract gains information-theoretic statements - I(embedding; latents) lower bounds, the data-processing inequality as the formal spine of "the encoder cannot create information", Fano bounds relating recovery error to mutual information - so the R1-R5 empirical R^2 rungs and the Lean proof share one vocabulary.

## Build-out order (Kimi ruling A)

1. NOW: absorb LeanInfoTheory into the quartet Lean leg (lake dependency, pinned rev) + add a Lean4Lean CI rail job on szl-verified-frontier.
2. SECOND: Dedukti export rail (Lean4Less + lean2dk) as a nightly verification job.
3. LAST, PER THEOREM: Rocq dual-proof of each contract statement as it is proven in Lean.

## Wiring

- The quartet wiring files gain their first true lean-leg artifact via this loop; the szl-receipt lean flag flips only after the Lean artifact exists (proof first).
- The coq flag in SZL-WIRING.json maps to rail 4; it flips only per-theorem as Rocq proofs land.
- Receipts for every rail verdict: wave-logs mesh/<date>/ouroboros/ovl-<theorem>/.
