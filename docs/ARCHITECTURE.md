# Architecture

Co-designed with Kimi Pro (kimi-k3.1-pro:cloud, think:false session, 2026-12-01); receipt in receipts/kimi-cto-codesign-20261201.json. PROPOSE-ONLY until Phase 1 lands and is approved.

## Ownership map

### Python (orchestration plane)
Owns orchestration, dataset and model adapters, reference implementations, test generation, receipt signing, and CI. It must not be the authority for numerical correctness: a Python result is a cross-check, never a certificate.

### Rust (execution plane)
Owns the production kernels: deterministic evaluation, block-KV cache operations, attention portability, and the initial material-response solver. Every kernel:
- exposes a versioned contract identifier (namespace/kernel:vN),
- pins an explicit floating-point mode and backend,
- uses canonical input/output encodings,
- ships reproducibility tests (repeated-run comparison, deterministic replay).

FA4-style attention is a portability target, not a promise of bit-identical results across GPUs; cross-backend differences are documented tolerances, not failures to hide.

### Lean 4 + mathlib (primary proof plane)
Owns the primary mathematical contracts: normed-error bounds, tolerance predicates, convergence and stability lemmas, the numerical assumptions of the acoustic solver, the executable receipt schema, and refinement proofs from abstract results to kernel-facing bounds. Use Lean where mathlib materially reduces the mathematical burden.

### Coq (independent companion plane)
Owns companion proofs where an independent foundation is valuable: receipt-chain validity, state-transition invariants for the block-KV cache, and selected checker correctness. Do not duplicate every Lean theorem: a small independently checkable Coq development is worth more than two shallow proof stacks.

## Verification pipeline

1. Kernel runs on pinned backend, emits execution witness (contract id, toolchain, input hashes, fp mode, backend, result, timings).
2. Checker (verified or independently implemented) validates contract-specific certificates against the witness.
3. CI combines proof checking (Lean, Coq), differential tests against Python references, deterministic replay, and conservative tolerance checks.
4. Receipts chain via prior_receipt hashes; the chain is append-only.
5. Any gap between theorem assumptions and machine arithmetic is recorded explicitly in the receipt assumptions field.

## Hard rules

- No kernel merges without a contract, a consumer, and a reference implementation.
- No certificate claims beyond what the proofs state; assumption labels are mandatory.
- No cross-repo rewrites: sibling estates (szl-acoustic-research, szl-muhu-frontier) are integrated through versioned adapters approved by their lane owners (Phase 4).
- Promoted claims require green CI plus lane-owner review; human approval for every promoted claim (Phase 5).