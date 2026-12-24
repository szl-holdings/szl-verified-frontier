# Replay runbook (v1, 2026-12-22)

Goal: prove the quartet can be replayed from public artifacts alone, on a clean machine, with canonical outputs inside declared tolerances. Replay is a PROMOTION gate: no binding or manifest goes PASS without an executed replay receipt.

## Preconditions (all must be green, else HOLD)
1. Exact protected-main commit re-read at execution time; no stale SHA.
2. Exact-head CI green on the commit being replayed.
3. Lockfiles respected (no environment drift; python -S for the stdlib harnesses; RUSTUP_TOOLCHAIN 1.100.1; lean-toolchain as committed).
4. GPU lane OFF unless the Blackwell admission lease is active and all CPU gates passed.

## Steps
1. Clean checkout at the exact commit (no cached build output, no dirty files).
2. Run the CPU baseline: python run_tests.py; cargo test --manifest-path rust/Cargo.toml; lean builds per lean-ci.yml and lean-mathlib-ci.yml; the coffee end-to-end demo receipt (examples/multilayer_absorber.coffee).
3. Run the quartet harnesses: scripts/test_quartet_hf_binding.py, scripts/test_quartet_receipts.py, scripts/test_quartet_verifier.py.
4. Record a receipt per replay: canonical inputs (hashes), stage outputs (bundle hashes), backend and float mode, wall clock, exit codes.
5. Interruption/resume: kill a replay mid-stage, resume from the last receipted step, require the final canonical outputs to match the uninterrupted run within tolerance.
6. Tamper rejection: alter one input byte, one output hash, one receipt field; each must be rejected with a named reason (a rejection is a pass; a crash or silent accept is a failure).
7. Independent second environment: repeat steps 1-4 on a different host/container; both receipts must agree within documented tolerances.
8. Verify every replay receipt with verifier/verify.py and archive the verdict JSONs.

## Tolerances and floats
Raw float hashes may differ across backends and float modes; the receipt records backend and float mode, and comparisons use the declared numeric_tolerance. Never hide numeric divergence: a tolerance breach is a FAIL, not a rounding note.

## Verdict
A replay pass yields a signed PASS-stage receipt linked by trace_id; anything missing, stale, or contradictory yields HOLD with named reasons. A HOLD here blocks promotion; it is a successful safety outcome.
