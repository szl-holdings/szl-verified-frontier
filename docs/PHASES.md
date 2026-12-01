# Phases

## Phase 0 - Charter (DONE 2026-12-01)
PROPOSE-ONLY charter, skeleton, receipt schema v1. Root commit 4fa1bc5; CI SHA-pinned green at 4d3a697.

## Phase 1 - Contract spine + COFFEE (DONE 2026-12-01, verified on main at 22f6dd3)

All lanes landed through reviewed, merged PRs (#1-#4, #6), all CI green:
- COFFEE v0.1 material-science language: lexer, parser, canonical IR, fail-closed validation, CLI (docs/COFFEE-SPEC.md). Python plane 32 tests green on a pristine clone.
- Reference solver contract szl-verified-frontier/coffee_tmm_1d:v1: 1D normal-incidence layered-medium response, rigid backing, band certification with df/2 edge tolerance. Semantics frozen at v1.
- Independent certificate checker (coffee/checker.py): transfer-matrix re-derivation, zero shared code, cross-method agreement ~4.4e-16, tamper-rejection failure tests green.
- Rust plane: cargo 1.100.1, 12 tests pass, exit 0: dot_f64 contract kernel, coffee_tmm_1d complex-math kernel, dot_dump/tmm_dump differential witnesses (PR #3, #4).
- Lean plane: stdlib theorems WithinAbsI + band_roundtrip (PR #2) and mathlib4 v4.35.0 theorems withinAbsR_self + band_roundtripR, 886 jobs zero warnings, separate lean-mathlib project + lean-mathlib-ci.yml green on main (PR #6).
- Kimi Pro completion review verdict: Phase 1 COMPLETE under her LAP-84 stated conditions (reviewed PRs only, no self-authorization, semantics frozen); nothing missing. Receipt content_sha256 9687a0282e0b8ddef9eb440c83ad4e29767b5c47b6360c240ccd3e93099a0e71.
- Apache-2.0 LICENSE added (estate licensing lap).

Phase 1 receipts live on HF SZLHOLDINGS/wave-logs (device laps) and in receipts/; the completion-verification evidence is in docs/PROVENANCE.md.

## Phase 2 - Deterministic evaluation and KV cache (IN PROGRESS)
Rung 1 DONE: mathlib band certificate (withinAbsR_self + band_roundtripR) merged, lean-mathlib CI green.

Queue (Kimi Pro co-review 2026-12-01, ranked):
1. Doc-truth pass - DONE (PR #7): README/PHASES/PROVENANCE match measured state.
2. D - 10-pass per-repo audit of szl-holdings: IN PROGRESS. Harness landed in audit/ (charter, schemas, run_pass.py, validate_receipts.py, audit.yml CI lane); pass01 provenance receipted on a clean checkout; passes 02-10 executing per the charter checklist. Produces the invariant inventory C needs (seeded in audit/inventory/invariants.json: 5 witnessed Phase-1 invariants + 3 open questions D must close). Kimi Pro ranking receipt 2026-12-01: D before C (content_sha256 c07ab83e).
3. C - block-KV deterministic cache: highest leverage, highest design risk; start only after D hands over the state-invariant list so Lean-checked invariants are grounded in observed repo behavior, with a runtime differential test (cache on vs off, bit-identical) alongside the proofs.

Banked risks (Kimi): (a) v1 semantics drift - version-pin the semantics document, gate semantic changes on a new version tag plus regenerated witnesses, add a golden-vector CI check on dump outputs; (b) C invariants written from imagination instead of audit facts; (c) cross-method agreement is necessary, not sufficient - add adversarial/known-answer benchmarks before Phase 4 adapters consume certificates.

**Gate:** proof-checked state invariants as applicable, differential tests, replay receipts, and documented cross-backend tolerance rather than universal bitwise claims.

## Phase 3 - Certified acoustic slice
Extend COFFEE to 1D/2D benchmarks with a Rust solver, Python reference, formal error theorem, and certificate checker; independent fixture verification and failure tests proving invalid certificates are rejected.
**Gate:** independent fixture verification, assumption coverage report, failure tests (tamper-rejection suite already live: coffee/checker.py).

## Phase 4 - Estate integration
Add adapters to szl-acoustic-research and szl-muhu-frontier through versioned APIs and fixtures.
**Gate:** consumer-contract tests in owning repos, no unreviewed cross-repo rewrites, and end-to-end receipts linking dataset, geometry, kernel, proofs, and output.

## Phase 5 - Frontier expansion
Add inverse design and additional kernels only after the certificate path survives adversarial review.
**Gate:** reproducible benchmark report, proof/assumption audit, performance budget, and human approval for every promoted claim.
