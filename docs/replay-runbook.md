# Replay runbook (v1, 2026-12-22)

Goal: prove the quartet can be replayed from public artifacts alone, on a clean machine, with canonical outputs inside declared tolerances. Replay is a PROMOTION gate: no binding or manifest goes PASS without an executed replay receipt.

## Preconditions (all must be green, else HOLD)
1. Exact protected-main commit re-read at execution time; no stale SHA.
2. Exact-head CI green on the commit being replayed.
3. Lockfiles respected (no environment drift; python -S for the stdlib harnesses; RUSTUP_TOOLCHAIN 1.100.1; lean-toolchain as committed). Install `cryptography==50.0.2` into an isolated environment before the dependency-bearing receipt, verifier and integration harnesses; the `-S` stdlib harnesses do not supply it.
4. GPU lane OFF unless the Blackwell admission lease is active and all CPU gates passed.

## Steps
1. Clean checkout at the exact commit (no cached build output, no dirty files).
2. Run the CPU baseline: python run_tests.py; cargo test --locked --manifest-path rust/Cargo.toml; lean builds per lean-ci.yml and lean-mathlib-ci.yml; the coffee end-to-end demo receipt (examples/multilayer_absorber.coffee).
3. Run the quartet harnesses: scripts/test_quartet_hf_binding.py, scripts/test_quartet_receipts.py, scripts/test_quartet_verifier.py.
4. Record a receipt per replay: canonical inputs (hashes), stage outputs (bundle hashes), backend and float mode, wall clock, exit codes.
5. Interruption/resume: kill a replay mid-stage, resume from the last receipted step, require the final canonical outputs to match the uninterrupted run within tolerance.
6. Tamper rejection: alter one input byte, one output hash, one receipt field; each must be rejected with a named reason (a rejection is a pass; a crash or silent accept is a failure).
7. Independent second environment: repeat steps 1-4 on a different host/container; both receipts must agree within documented tolerances.
8. Verify every replay receipt with verifier/verify.py and archive the verdict JSONs.

## Tolerances and floats
Raw float hashes may differ across backends and float modes; the receipt records backend and float mode, and comparisons use the declared numeric_tolerance. Never hide numeric divergence: a tolerance breach is a FAIL, not a rounding note.

The bounded COFFEE candidate in `scripts/fixtures/quartet_replay/coffee-comparison-contract-v1.json` defines exact frequency-grid, point-count, decision and witness comparisons, with an absolute `2^-50` limit for dimensionless alpha values. `scripts/quartet_replay_compare.py` compares declared selectors and metadata in two existing receipts. Only `created_at` is explicitly volatile; other unselected fields are outside comparison scope. Its full-document hashes include `created_at`; no digest exclusion is claimed. Toolchain objects are required and reported, but version differences are allowed and do not establish execution independence. This candidate is not owner-authorized, does not rebind the historical source binding, and cannot establish independent execution by itself. Any tolerance change is a reviewed contract change, never an in-place repair of a failure.

## Bounded executable COFFEE fixture (not full quartet replay)

`docs/quartet-replay-candidate.json` is a separately identified, unapproved candidate. It does not replace the historical `docs/quartet-replay-recipe.json` or its binding. `python -B -S scripts/quartet_replay_fixture.py run --repo . --work <new-directory>` executes only the declared COFFEE fixture stages; `resume` revalidates checkpoint identity and artifact hashes before continuing. `self-test` exercises real subprocess interruption/resume and synthetic input, output, receipt and record tamper rejection. Portable failure regressions are in `scripts/test_quartet_replay_fixture.py`; CI invokes them and the comparator tests explicitly.

Before a command launches, the driver authenticates the declared source closure and driver, then copies declared inputs into a temporary detached execution directory without symlinks. It compares checkout and detached-copy identities before launch, samples them at approximately 10 ms while the child is alive, compares them after exit, and terminates the child on a detected change. Failed stages are included in the unsigned observation but are never added to resumable completed state. Early run/resume rejection writes a minimal `REJECTED` HOLD observation; stage failure writes `INCOMPLETE` and exits nonzero.

This mechanism does **not** establish OS-level immutability, complete dependency capture, or hostile same-process attacker resistance. It cannot exclude a mutate/restore wholly between samples. OS, standard library, external imports and transitive process execution are not fully captured; the Python executable hash alone is not interpreter closure. An observation is unsigned, always HOLD, and cannot establish independent execution, full replay, signed provenance or production readiness.

## Verdict
A replay pass yields a signed PASS-stage receipt linked by trace_id; anything missing, stale, or contradictory yields HOLD with named reasons. A HOLD here blocks promotion; it is a successful safety outcome.
