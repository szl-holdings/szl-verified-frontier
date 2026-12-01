# szl-verified-frontier

One initiative, one repo family, one receipt format: a verified-computing stack for the SZL Holdings estate in which every frontier claim is machine-checkable.

**Status: PROPOSE-ONLY charter (Phase 0).** No performance claims, no merged gates, nothing certified yet. Everything here is a proposal until the owner and lane owners approve.

## Mission

Python orchestrates experiments and emits portable receipts; Rust executes deterministic numerical kernels; Lean 4 + mathlib and Coq establish the contracts those kernels must satisfy. Start with reproducible evaluation and error-bounded material response, then apply the same machinery to acoustic and metamaterial research (szl-acoustic-research, szl-muhu-frontier). The objective is not to prove an entire AI or solver correct; it is to make selected numerical claims, tolerances, and evidence chains independently checkable.

## The quartet

- **Python** - orchestration, dataset/model adapters, reference implementations, test generation, receipt signing, CI. Never the authority for numerical correctness.
- **Rust** - production kernels: deterministic evaluation, block-KV cache operations, attention portability, and the material-response solver. Every kernel exposes a versioned contract identifier, an explicit floating-point/backend mode, canonical input/output encodings, and reproducibility tests. FA4-style attention is a portability target, not a promise of bit-identical results across GPUs.
- **Lean 4 + mathlib** - the primary mathematical contracts: normed-error bounds, tolerance predicates, convergence/stability lemmas, the executable receipt schema, and refinement proofs from abstract results to kernel-facing bounds. Used where mathlib materially reduces the mathematical burden.
- **Coq** - companion proofs where an independent foundation is valuable: receipt-chain validity, state-transition invariants for the block-KV cache, selected checker correctness. Small and independently checkable; no duplication of the Lean stack.

Kernels do not prove themselves by passing tests. Rust exports execution witnesses and boundary data; a small verified or independently implemented checker validates contract-specific certificates. CI combines proof checking, differential tests against Python references, deterministic replay on pinned backends, and conservative tolerance checks. Any gap between theorem assumptions and machine arithmetic must be explicit in the receipt.

## The dream: certificate-carrying acoustic metamaterial solver

Given a cell geometry, material parameters, a frequency band, and a mesh, Rust computes band-gap and transmission response while emitting a certificate bounding discretization and numerical error. Lean/mathlib proves the error-bound framework under stated PDE, mesh, and arithmetic assumptions; Coq checks the certificate and refinement-chain invariants. An inverse-design loop may propose exotic geometries, but a design may be labelled certified only when its predicted attenuation band survives the explicit bounds. Simulation certificates never replace physical validation.

## Reading order

1. docs/ARCHITECTURE.md
2. docs/PHASES.md
3. docs/PROVENANCE.md
4. receipts/receipt-schema.v1.json

## Estate walls (inherited, non-negotiable)

Fail-closed. No gate weakening. Receipts append-only. No self-approval. Zero-stomp on sibling lanes. Numerical certificates are not physical truth: assumption labels and experimental validation are mandatory before any material or deployment claim.