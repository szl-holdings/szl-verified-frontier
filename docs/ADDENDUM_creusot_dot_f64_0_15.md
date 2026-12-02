# Addendum: Creusot 0.14.0 / 0.15.0 update to the dot_f64 proposal

Lap: leader-scrape 2026-12-02. Kimi ruling: LEADER-ABSORB-LEAP-CREUSOT-ACOUSTIPY
(nonce KIMI-LEADERSCRAPE-20261202-8c4f21). Propose-only addendum; the parent
proposal docs/PROPOSAL_creusot_dot_f64.md lives in PR #30 and is NOT edited
here. Merge into PR #30 later only by explicit instruction after a fresh
conflict scan.

## New Creusot releases since the parent proposal was drafted

- Creusot 0.14.0 (changelog 2026-10-09, devlog 2026-10-13): partial orders,
  VC generation work, rust-analyzer support.
- Creusot 0.15.0 (devlog 2026-11-20): logical aliases, derive DeepModel,
  discriminants.

Source: devlog.creusot.rs; announcements on users.rust-lang.org by the Creusot
team (Laboratoire Methodes Formelles).

## Impact on dot_f64 feasibility

1. Toolchain pin moves to Creusot 0.15.0 plus its exactly compatible Rust
   toolchain and dependency lock; the PoC must record the pin in its first
   commit. No floating creusot version anywhere.
2. Re-check the parent proposal's assumptions against 0.14/0.15 features:
   - derive DeepModel may simplify the f64 deep-model plumbing the parent
     proposal expected to write by hand.
   - discriminants and logical aliases may reduce boilerplate in the match
     structure around dot_f64's accumulator loop.
   - rust-analyzer support (0.14) improves the authoring loop for the PoC,
     though it does not change proof obligations.
3. Ruling unchanged and restated: structural safety first; FP faithfulness
   staged. No claim of numerical correctness for dot_f64 from structural
   proofs alone. Rounding semantics, FP model, and the oracle differential
   must be proved or explicitly bounded before any correctness claim.

## Execution route

- POST-BENCH on the local device (small PoC) or SALAD-ROUTE for a batch
  matrix over dot_f64 variants, per the ruling's supercomputer routing.
- Fail-closed: if any toolchain pin, license, provenance, or disclosure check
  fails, stop at this doc stage and keep the implementation unmerged.
