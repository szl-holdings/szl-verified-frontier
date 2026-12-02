# Proposal: Creusot feasibility note for dot_f64 (propose-only)

Status: PROPOSE-ONLY draft study. Nothing here is certified. Authored under Kimi Pro ruling
STAGED-GO-LPBench-Protected (nonce KIMI-RUSTCOFFEE-20261202-8e41b7); heavy execution
(cargo/creusot/SMT) is deferred until the LPBench benchmark run completes, per the
CPU-contention guard. Source-verified against szl-verified-frontier main (d2c20df6) on 2026-12-02.

## 1. Target

`szl-verified-frontier/dot_f64:v1`, defined in `rust/src/lib.rs`:

```rust
pub const FP_MODE_DOT_F64: &str = "f64/strict-left-to-right/no-simd/no-fma";

pub fn dot_f64(a: &[f64], b: &[f64]) -> Result<f64, String> {
    if a.len() != b.len() { return Err("length mismatch".to_string()); }
    let mut acc: f64 = 0.0;
    for i in 0..a.len() { acc += a[i] * b[i]; }
    Ok(acc)
}
```

Existing evidence is runtime and differential, not static:
- unit tests: known value (32.0), deterministic replay compared by `to_bits()`, fail-closed length mismatch;
- differential witness receipt `receipts/rust-differential-dot-f64-20261201.json` (pass05_rust_differentials)
  comparing the Rust kernel against the Python reference plane.

Creusot would add a *static proof* layer that the runtime witness cannot provide: the witness
shows the kernel behaved on the inputs it saw; a Creusot proof shows it must behave on all inputs.

## 2. Feasibility assessment

Split the obligation; do not attempt the whole proof at once.

**(a) Structural safety: feasible now.**
- `#![creusot_contracts]\` module wrapper; annotations added in a propose-only PR, never changing
  `FP_MODE_DOT_F64` or the public signature.
- `#[requires(a.len() == b.len())]` + `#[ensures(result.is_ok())]` removes the `Err` path from the
  proof obligation; the fail-closed runtime branch stays (contracts prove the happy path, the branch
  remains for unverified callers).
- Loop invariants: `acc` equals the left-to-right partial sum (as a mathematical value, see (b)),
  indices in bounds, no panic. These are bread-and-butter Creusot obligations.

**(b) Floating-point faithfulness: the hard part, staged.**
The FP_MODE pin ("strict left-to-right, no SIMD, no FMA") is exactly what makes the computation a
*fixed sequence of IEEE-754 operations*. Two rungs:
- Rung 1 (bit-determinism): prove that for equal inputs the loop computes identical bits across
  runs/backends that honor the pin. This is the property the deterministic-replay test currently
  samples empirically; Creusot + an SMT with IEEE-754 semantics (Z3 or CVC5, both native) can
  discharge it because the sequence of ops is fully determined.
- Rung 2 (semantic bound): relate the FP sum to the real-valued sum with an explicit error bound
  (n * eps). This is where SMT FP reasoning gets expensive; if Z3/CVC5 churn, the fallback is an
  interval argument proved in the Lean plane (which already owns tolerance/error-bound contracts
  per docs/COFFEE-SPEC.md's phase plan) with Creusot proving the operational skeleton.
Do not promise Rung 2 in v1 of this proposal; Rung 1 + structural safety is the deliverable.

## 3. Resource budget (schedule post-LPBench)

- Toolchain: rust-toolchain + `cargo creusot` + creusot-contracts, Z3 (primary), CVC5 (fallback).
- Cost estimate: the loop VC for 64-128 element vectors is minutes, not hours; total PoC including
  setup well under one device-hour. STILL deferred: the LPBench run's agent sessions are time-capped
  (5400 s working each) on the same device; CPU contention lowers measured scores and would
  invalidate the same-budget comparison against the published baselines.

## 4. Integration plan

- The ExecutionWitness stays: runtime evidence and static proof are complementary, not substitutes.
- Receipts: a Creusot pass emits its own receipt (creusot version, solver, verdict, annotated file
  hash) into `receipts/`, chained like every other evidence artifact.
- The Rust mirror of coffee_tmm_1d (`rust/src/tmm.rs`) is the natural second target AFTER dot_f64,
  reusing the same annotation pattern.

## 5. Guards

Propose-only; owner-gated merge; no changes to kernel semantics, FP mode, or existing receipts;
no sibling stomps (open PRs #28 audit/c/cache-differential and #29 passatk-evalset verified
non-overlapping with this file on 2026-12-02).
