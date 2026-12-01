# Phases

Phase 0 (this commit): PROPOSE-ONLY charter, skeleton, and receipt schema. Nothing is certified; lean/ and coq/ stubs are UNVERIFIED until the Phase 1 toolchain lands (see docs/PROVENANCE.md).

## Phase 1 - Contract spine (one engineer, days not months)
Create the repository, ADRs, one tiny Rust kernel, Python reference and runner, the JSON receipt schema, and one proved toy tolerance theorem.
**Gate:** clean CI, proof check, repeated-run comparison, and a receipt recording commit, toolchain, inputs, backend, and result.

## Phase 2 - Deterministic evaluation and KV cache
Implement pinned CPU replay first, then block-KV transitions and selected attention backends.
**Gate:** Lean/Coq-checked state invariants as applicable, differential tests, replay receipts, and documented cross-backend tolerance rather than universal bitwise claims.

## Phase 3 - Certified acoustic slice
Deliver one bounded 1D/2D benchmark with a Rust solver, Python reference, formal error theorem, and certificate checker.
**Gate:** independent fixture verification, assumption coverage report, and failure tests proving invalid certificates are rejected.

## Phase 4 - Estate integration
Add adapters to szl-acoustic-research and szl-muhu-frontier through versioned APIs and fixtures.
**Gate:** consumer-contract tests in owning repos, no unreviewed cross-repo rewrites, and end-to-end receipts linking dataset, geometry, kernel, proofs, and output.

## Phase 5 - Frontier expansion
Add inverse design and additional kernels only after the certificate path survives adversarial review.
**Gate:** reproducible benchmark report, proof/assumption audit, performance budget, and human approval for every promoted claim.