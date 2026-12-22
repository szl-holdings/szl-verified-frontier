# Architecture

Co-designed with Kimi Pro (kimi-k3.1-pro:cloud, think:false session, 2026-12-01); receipt in receipts/kimi-cto-codesign-20261201.json. The Coq plane proposed in that session was superseded on 2026-12-01 by the owner's clarification: COFFEE is the material-science language (docs/PROVENANCE.md).

## Ownership map

### Python (orchestration plane) — OPERATIONAL
Owns orchestration, the receipt chain, reference implementations, test generation, and CI. It must not be the authority for numerical correctness: a Python result is a cross-check, never a certificate. The receipt emitter (python/szl_verified_frontier/emit_receipt.py) implements szl-receipt/v1 with append-only chaining via prior_receipt hashes.

### COFFEE (material-science language) — OPERATIONAL v0.1
Owns the specification surface: materials, stacks, bands, targets, programs. Deterministic hand-written lexer + recursive-descent parser -> canonical JSON IR (hash anchors the receipt chain) -> semantic validation (fail-closed) -> solver contract invocation. Spec and grammar: docs/COFFEE-SPEC.md.

### Rust (execution plane) — PENDING TOOLCHAIN
Owns the production kernels: deterministic evaluation, block-KV cache operations, attention portability, and the material-response solver. Every kernel:
- exposes a versioned contract identifier (namespace/kernel:vN),
- pins an explicit floating-point mode and backend,
- uses canonical input/output encodings,
- ships reproducibility tests (repeated-run comparison, deterministic replay).

The dot_f64 contract-spine kernel and tests are in rust/ (not yet compiled in this seat; UNVERIFIED until the toolchain lands). Differential tests against the Python COFFEE reference land with it. FA4-style attention is a portability target, not a promise of bit-identical results across GPUs.

### Lean 4 + mathlib (primary proof plane) — PENDING TOOLCHAIN
Owns the primary mathematical contracts: normed-error bounds, tolerance predicates (WithinAbs), convergence and stability lemmas, the numerical assumptions of the acoustic solver, the executable receipt schema, and refinement proofs from abstract results to kernel-facing bounds. The stub in lean/ is UNVERIFIED until the pinned toolchain compiles it.

### Superseded: Coq companion plane
The 2026-12-01 owner clarification ("coffee as material science language") re-scoped COFFEE from Coq to the material-science language. The Coq certificate-checker stub was removed; its duties (receipt-chain validity, checker correctness) move into the Lean plane and the independently implemented Python checkers until a third proof foundation is genuinely needed. History preserved in docs/PROVENANCE.md.

## Verification pipeline

1. COFFEE source parses and validates fail-closed; canonical IR hash recorded.
2. Kernel/solver runs on a pinned backend, emits a receipt (contract id, toolchain, input hashes, fp mode, backend, result, tolerances, assumptions, prior receipt).
3. Checker (verified or independently implemented) validates contract-specific claims against the receipt; receipts chain via prior_receipt hashes; append-only.
4. CI runs the full test suite plus deterministic replay and tolerance checks.
5. Any gap between theorem assumptions and machine arithmetic is recorded explicitly in the receipt assumptions field.

## Hard rules

- No kernel merges without a contract, a consumer, and a reference implementation.
- No certificate claims beyond what the proofs state; assumption labels are mandatory.
- No cross-repo rewrites: sibling estates (szl-acoustic-research, szl-muhu-frontier) are integrated through versioned adapters approved by their lane owners (Phase 4).
- Promoted claims require green CI plus lane-owner review; human approval for every promoted claim (Phase 5).
