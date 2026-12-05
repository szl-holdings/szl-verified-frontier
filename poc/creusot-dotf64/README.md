# Creusot 0.15.0 dot_f64 structural-safety PoC (propose-only, CI on GitHub Actions)

Ruling: KIMI-MASSCOMP-20261202-d90f3b (MASSCOMP-GATED-GO). Zero device CPU:
the LPB117 resume keeps the device; this PoC proves on GitHub Actions
runners only. Salad NOT involved.

## Claim boundary
Structural safety only for dot_f64: loop bounds + fail-closed length
mismatch. No numerical accuracy. No FP faithfulness (staged).

## Pins (law)
- creusot-contracts =0.15.0 (exact), Creusot toolchain tag v0.15.0
- why3 1.8.2 (workflow aborts on any other version)
- provers: z3 (apt) + cvc5 (pip), versions logged; provers_parallelism
  handled by creusot Config; replay gate below
- cargo --locked everywhere after in-run lockfile generation

## Disclosed adaptations (fail-closed, no manufacture)
- Cargo.lock is generated IN-RUN from the exact `=` pins (a lockfile cannot
  be generated off-device without executing cargo, and the device is
  CPU-protected by the live LPB117 run). The workflow then runs
  cargo build/test/creusot --locked; the generated lockfile is uploaded as
  an artifact. Any resolution drift from the pins fails the run.
- why3.conf is regenerated in-run by `why3 config detect` (a committed
  static prover config would risk stale paths); the generated file is
  uploaded as an artifact.
- First CI run may surface install-path frictions (subcommand shapes for
  0.15.0); fixes land ONLY on this propose branch as CI-receipted commits.
  No ledger claim until Actions artifacts exist (ruling B, receipts-after-
  artifacts).

## Receipts flow
Actions run URL + artifacts -> PR evidence comment -> wave-logs -> ledger.

## CI status note (2026-12-05)
The workflow did not register a check run on the opening PR event; this commit re-triggers the pull_request synchronize event to re-evaluate. If it still does not run, the workflow definition will be revised on this branch only (CI-receipted).
