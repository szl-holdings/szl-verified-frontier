# Phases

## Phase 0 - Charter (DONE 2026-12-01)
PROPOSE-ONLY charter, skeleton, receipt schema v1. Root commit 4fa1bc5; CI SHA-pinned green at 4d3a697.

## Phase 1 - Contract spine + COFFEE (IN PROGRESS, owner GO 2026-12-01)

**Operational now (this seat, Python plane):**
- COFFEE v0.1 material-science language: lexer, parser, canonical IR, fail-closed validation, CLI (docs/COFFEE-SPEC.md).
- Reference solver for the first contract szl-verified-frontier/coffee_tmm_1d:v1: 1D normal-incidence layered-medium response, rigid backing, band certification with df/2 edge tolerance.
- Receipt chain live: szl-receipt/v1 with prior_receipt linking; demo certificate receipts/phase1-demo-certificate-20261201.json.
- Test suite: 23 tests (lexing, parsing, canonical determinism, validation fail-closed, physics sanity, band finding, chain linking, end-to-end determinism).

**Gate for Phase 1 completion (pending toolchain on the device rail):**
- Rust kernel compiles + differential tests against the Python reference + repeated-run determinism gate in CI.
- Pinned Lean 4 + mathlib toolchain compiles lean/; the toy tolerance theorem proof-checks; assumptions wired into receipts.
- Receipts record commit, toolchain, inputs, backend, and result for every run.

## Phase 2 - Deterministic evaluation and KV cache
Implement pinned CPU replay first, then block-KV transitions and selected attention backends.
**Gate:** proof-checked state invariants as applicable, differential tests, replay receipts, and documented cross-backend tolerance rather than universal bitwise claims.

## Phase 3 - Certified acoustic slice
Extend COFFEE to 1D/2D benchmarks with a Rust solver, Python reference, formal error theorem, and certificate checker; independent fixture verification and failure tests proving invalid certificates are rejected.
**Gate:** independent fixture verification, assumption coverage report, failure tests.

## Phase 4 - Estate integration
Add adapters to szl-acoustic-research and szl-muhu-frontier through versioned APIs and fixtures.
**Gate:** consumer-contract tests in owning repos, no unreviewed cross-repo rewrites, and end-to-end receipts linking dataset, geometry, kernel, proofs, and output.

## Phase 5 - Frontier expansion
Add inverse design and additional kernels only after the certificate path survives adversarial review.
**Gate:** reproducible benchmark report, proof/assumption audit, performance budget, and human approval for every promoted claim.
