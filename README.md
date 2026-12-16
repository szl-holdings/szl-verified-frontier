# szl-verified-frontier

One initiative, one repo family, one receipt format: a verified-computing stack for the SZL Holdings estate in which every frontier claim is machine-checkable.

**Status: Phase 1 COMPLETE and verified (2026-12-01). Phase 2 IN PROGRESS.** COFFEE v0.1 is implemented and tested; the Rust kernel plane compiles and passes all tests (cargo 1.100.1: dot_f64 contract kernel + coffee_tmm_1d complex-math kernel with differential dump witnesses); the Lean stdlib and mathlib4 v4.35.0 theorem planes are merged with CI green; every certificate is validated by an independent second-method checker. Phase 2 rung 1 (mathlib band certificate) is merged; the Phase 2 queue (Kimi Pro co-review, 2026-12-01) is the 10-pass per-repo audit (D: harness landed in audit/; all 10 passes are receipted in audit/receipts/szl-verified-frontier/, each with all_ok true; last receipt committed 2026-12-01), then block-KV (C). The audit charter, schemas, tools, and the invariant inventory C will consume live in audit/. The pass@k harness rung is added (exact estimator, propose-only) and does not alter the D-before-C order. Still PROPOSE-ONLY for every claim beyond what the receipts state: no physical validation has occurred.

## Scope and data boundary

The repository aims to make selected numerical claims, tolerances, and evidence chains independently checkable, not to prove an entire AI or solver correct. Every claim beyond what the receipts state remains PROPOSE-ONLY, and no physical validation has occurred. Clinical scope and data acceptance, including non-clinical status, patient data, and PHI, are UNKNOWN.

## Published release evidence

The [v0.1.0 release](https://github.com/szl-holdings/szl-verified-frontier/releases/tag/v0.1.0) binds the source commit `371acbfc3bcbc2153da935d9977386783fd297f6` to a release manifest, signature and signing certificate. This is a source-provenance checkpoint, not a certification of all numerical claims, hardware performance, physical material response or live deployments.

From a checkout containing the manifest verifier, fetch the three public assets into a new directory and verify the exact source identity and published byte digest:

## What this is NOT

- The v0.1.0 release is a source-provenance checkpoint, not a certification of all numerical claims, hardware performance, physical material response, or live deployments.
- Python is never the authority for numerical correctness.
- Manifest byte and identity checks alone do not establish signer trust; the verifier intentionally reports `signature_verified: false`.
- Failed verification or missing required assets holds the release for explicit reconciliation.
- Transparency-log or certificate checks are not disabled to obtain a green result.

```bash
mkdir -p release-evidence-v0.1.0
gh release download v0.1.0 --repo szl-holdings/szl-verified-frontier \
  --pattern 'release-manifest.json*' --dir release-evidence-v0.1.0
python3 tools/verify_release_manifest.py release-evidence-v0.1.0/release-manifest.json \
  --repo szl-holdings/szl-verified-frontier --tag v0.1.0 \
  --head-sha 371acbfc3bcbc2153da935d9977386783fd297f6 \
  --sha256 a6b0d6c7061e2a5eb613bb2293d41dc263088f1e5551d7b4b4500581efca244e
```

The verifier intentionally reports `signature_verified: false`: byte and identity checks alone do not establish signer trust. With a trusted Cosign v2.6.6 installation, verify the separate Base64-encoded release signature and certificate against the exact tag workflow identity:

```bash
cd release-evidence-v0.1.0
base64 --decode release-manifest.json.sig > manifest.sig.der
base64 --decode release-manifest.json.crt > manifest.pem
cosign verify-blob release-manifest.json \
  --signature manifest.sig.der --certificate manifest.pem \
  --certificate-identity 'https://github.com/szl-holdings/szl-verified-frontier/.github/workflows/release-sign.yml@refs/tags/v0.1.0' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

Do not disable transparency-log or certificate checks to obtain a green result. If verification fails or required assets are missing, the release is held for explicit reconciliation. The signing workflow rejects mismatched manifest identities and does not overwrite a partial signature/certificate set. Numerical and physical verification remain governed by their own receipts.

## Mission

Python orchestrates experiments and emits portable receipts; Rust executes deterministic numerical kernels; Lean 4 + mathlib establishes the contracts those kernels must satisfy; COFFEE is the material-science language in which material systems are specified, hashed canonically, and certified. Start with reproducible evaluation and error-bounded material response, then apply the same machinery to acoustic and metamaterial research (szl-acoustic-research, szl-muhu-frontier). The objective is not to prove an entire AI or solver correct; it is to make selected numerical claims, tolerances, and evidence chains independently checkable.

## The quartet

- **Python** - orchestration, receipt chain, reference implementations, test generation, CI. Never the authority for numerical correctness.
- **Rust** - production kernels: deterministic evaluation, block-KV cache operations, attention portability, and the material-response solver. Every kernel exposes a versioned contract identifier, an explicit floating-point/backend mode, canonical input/output encodings, and reproducibility tests. FA4-style attention is a portability target, not a promise of bit-identical results across GPUs.
- **Lean 4 + mathlib** - the primary mathematical contracts: normed-error bounds, tolerance predicates, convergence/stability lemmas, the executable receipt schema, and refinement proofs from abstract results to kernel-facing bounds. Stdlib plane (lean/) and mathlib4 v4.35.0 plane (lean-mathlib/) both compile and are CI-checked.
- **COFFEE** - the material-science language: materials, layered stacks, frequency bands, and certification targets, lowering to a canonical hashable IR that anchors the receipt chain. Spec: docs/COFFEE-SPEC.md.

Kernels do not prove themselves by passing tests. Rust exports execution witnesses and boundary data; a small verified or independently implemented checker validates contract-specific certificates. CI combines proof checking, differential tests against Python references, deterministic replay on pinned backends, and conservative tolerance checks. Any gap between theorem assumptions and machine arithmetic must be explicit in the receipt.

## Operational right now

    python -m unittest discover -s tests        # Python plane: 32 tests green
    python -m coffee.cli examples/multilayer_absorber.coffee --out receipt.json

    cargo test --manifest-path rust/Cargo.toml  # Rust plane: 12 tests green (cargo 1.100.1)

    # Lean plane: stdlib theorems in lean/, mathlib4 v4.35.0 band certificate in lean-mathlib/
    cd lean-mathlib && lake build

Every certificate is validated by an INDEPENDENT checker (coffee/checker.py): the solver plane certifies with the impedance-recursion method, the checker re-derives the same physics through 2x2 transfer matrices and rejects tampered, inflated, or hash-mismatched certificates. Failure tests prove invalid certificates are rejected.

The example certifies a real design: light slow foam (8 kg/m3, 80 m/s, loss 0.6, 0.10 m) over a 0.15 m air gap in front of a rigid wall absorbs >= 0.90 over 690-2000 Hz (5 Hz grid, 361 points). Evidence receipt: receipts/phase1-demo-certificate-20261201.json. This is evidence under the stated assumptions (docs/COFFEE-SPEC.md), not measured physics.

All planes verified on a pristine clone of main (22f6dd3) on 2026-12-01; see docs/PROVENANCE.md.

## Phase 2 D audit

The 10-pass per-repo audit (charter: audit/charter.md) measures the estate before C (block-KV) is designed. Harness: audit/tools/run_pass.py (fail-closed receipt writer) and audit/tools/validate_receipts.py (CI validation, audit.yml). The invariant inventory C consumes is audit/inventory/invariants.json: five witnessed Phase-1 invariants cited to receipts, three open questions (determinism, canonicalization idempotence, cross-platform envelope) that D must close.

## pass@k harness (Phase 2 rung, PROPOSE-ONLY)

passatk/ is the pass@k harness rung of the docs/PHASES.md ladder. It consumes per-sample pass/fail verdicts produced by the merged Rust differential targets and computes the unbiased Chen et al. 2021 pass@k estimator in exact integer/Fraction arithmetic (no floats, no GPU, stdlib only). The harness itself is differentially tested by brute-force subset enumeration against the closed form, satisfying the repo rule that no new verification tool lands without a differential test of the tool (run with --self-differential; the witness is embedded in receipts). This rung evaluates recipes against targets and grows the evaluation set toward 20/50/100 targets; it does not re-verify target semantics, it does not alter the propose-only status of PR #8, and it does not unblock block-KV (C). Targets with n < k are reported UNAVAILABLE and never imputed.

    python -m passatk.harness --results examples/passatk-demo.json --k 1,5,10 --self-differential

The evaluation set has 10,000 measured targets (examples/passatk-evalset-20261202.json): 8,000 dot_f64 targets x 50 samples each (bit-exact Python-vs-Rust verdicts) and 2,000 tmm targets x 200 frequency samples each (absolute deviation <= 1e-12), 800,000 measured samples total, built by tests/differential/build_passatk_evalset.py. This is a scale-strain rung: it exercises the harness, receipts, and artifacts at 10,000-target volume; it adds no statistical signal beyond the 50-target milestone (pass@k was already saturated) and does not unblock block-KV (C). Per-target (n, c) counts and the harness receipt chain are pinned by tests/test_passatk_evalset.py: the measurement receipt (receipts/passatk-evalset-measured-20261202.json) is the sha256 prior of the evaluation receipt (receipts/passatk-evalset-20261202.json). Aggregate numbers live in receipts, never in prose, and every claim stays PROPOSE-ONLY.

## Reading order

1. docs/COFFEE-SPEC.md
2. docs/ARCHITECTURE.md
3. docs/PHASES.md
4. docs/PROVENANCE.md
5. receipts/receipt-schema.v1.json
6. audit/charter.md

## Estate walls (inherited, non-negotiable)

Fail-closed. No gate weakening. Receipts append-only. No self-approval. Zero-stomp on sibling lanes. Numerical certificates are not physical truth: assumption labels and experimental validation are mandatory before any material or deployment claim.
