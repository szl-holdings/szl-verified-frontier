# Creusot 0.15.0 tmm A4: one proof-carrying evaluation receipt (propose-only, CI on GitHub Actions)

Estate rung A4: freeze one kernel target (the tmm layer recursion,
coffee_tmm_1d:v1) and prove one explicitly bounded property, then bind
code + toolchain + proof executor + the prior pass@k evidence chain by
hashes in a receipt validated by an independent minimal checker.

## Claim boundary
Structural safety only for the tmm recursion: in-bounds layer-tuple
access over the back-to-front loop, termination, fail-closed empty input.
No numerical accuracy. No FP faithfulness (staged). The complex
arithmetic bodies are opaque in this PoC.

## Pins (law)
- creusot-contracts =0.15.0 (exact), Creusot toolchain tag v0.15.0
- why3 1.8.2 (creusot-INSTALL-managed; workflow aborts on any other version)
- provers: z3 (apt) + cvc5 (pip), versions logged; replay gate in workflow
- why3find.json: project prover config pinned to z3 + cvc5 only
  (upstream v0.15.0 template; alt-ergo/cvc4 not installed in CI)
- cargo --locked everywhere after in-run lockfile generation

## Receipt + independent checker
- `checker.py --generate --run-url` writes `receipts/a4_receipt.json`
  binding: src/lib.rs, Cargo.toml, the workflow yml, the CI lockfile,
  toolchain pins, the A3 pass@k measurement receipt (sha256
  b1fdc81fadc0f0715ad6174fca60ef16686e625383ee5c66cf92a0201215e136) and
  PR #29 HEAD (eb0e658f...).
- `checker.py` re-derives every binding from the tree and exits 1 on
  any missing/stale/mismatched component. Fail-closed, no warning-pass.
- The committed receipt carries the tree bindings; the CI artifact
  receipt adds the in-run lockfile hash and run URL.

## Disclosure
Seat-drafted after the Kimi rail went unresponsive mid-lap; advisory
review owed on rail recovery (Kimi never gates). Distinct lane from the
dot_f64 PoC (#33). Salad NOT involved; zero device CPU.

Lap-2/3 CI-truth note: creusot 0.15.0 has no `prove` subcommand; the
default `cargo creusot` runs coma+prove stages and `--only prove`
replays. cargo flags go after `--`. INSTALL accepts `--external` only
for provers (z3/cvc5) and manages why3/why3find itself. Verified against
the v0.15.0 sources; Kimi consult (KIMI-A4-PROVE-20261202) honestly
returned UNKNOWN and is credited for the introspection method.
