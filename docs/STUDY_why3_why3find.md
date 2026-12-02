# Study: Why3 1.8.x + why3find (prover orchestration layer under Creusot)

Lap: full-execution 2026-12-02. Kimi ruling: FULL-EXECUTION-LOCKSTEP
(nonce KIMI-FULLEXEC-20261202-b7e93a, receipt content_sha256
d3ed7a8ea2bca9720123118bb40ffdef55a04715ea83c652e6c33aa8c5628759).
Propose-only doc. Zero device CPU (LPBench full run live); authored via
GitHub API; all execution staged behind post-bench gates.

## Why this leader matters to us

Our dot_f64 PoC (PR #30 proposal + PR #31 addendum) runs on Creusot 0.15.0,
and Creusot does not prove alone: it lowers Rust contracts to Why3 goals and
discharges them with SMT provers orchestrated by Why3 + why3find. Whoever
configures that layer controls PoC latency and reproducibility.

## Leaders scraped (attribution: all below belongs to their authors)

### Why3 1.8.x platform
Source: why3.gitlabpages.inria.fr (Why3 1.8.2 docs; 1.8 released September
2025). Authors: Bobot, Filliatre, Marche, Melquiond, Paskevich
(Paris-Saclay/CNRS/Inria).
- deductive verification platform: task transformations, proof sessions,
  prover replay, obsolete-proof cleanup; external provers plugged in via
  detection config.

### Creusot's orchestration config (why3find path)
Source: creusot-rs/creusot INSTALL + Config.toml (DeepWiki index).
- INSTALL options: --external why3-and-why3find, altergo, z3, cvc4, cvc5;
  --no-check-version escape hatch (avoid: pins are law).
- Config.toml: version, provers_parallelism, per-tool blocks ([why3],
  [why3find], [altergo], [z3], [cvc4], [cvc5]) each with builtin/external
  mode + path + check_version.
- why3.conf: Why3-side prover detection config.
- CI recipes pin Why3 + provers and run replay; provers_parallelism tuning
  is documented (start at 2, not max).

## Absorbable patterns (what we take for the dot_f64 PoC)

1. PoC driver must pin and echo FIVE tools, not one: creusot 0.15.0, why3
   1.8.2, why3find (creusot-bundled version), z3, cvc5 (altergo optional).
   Every version echoed into the receipt; any drift => PIN_FAIL, stop.
2. Config.toml with per-tool check_version=true and external-mode paths for
   provers we install ourselves; provers_parallelism=2 initially (device
   will still be post-bench; do not assume idle cores).
3. Proof-session hygiene from Why3 doctrine: replay must pass with zero
   obsolete goals; a proof that only passes fresh is not a receipt.
4. Prover matrix honesty: report per-prover outcomes (z3 vs cvc5) in the
   receipt; a goal discharged by only one prover is disclosed as such.
5. FP faithfulness (staged, unchanged ruling): IEEE-754-native SMT reasoning
   happens at this layer; no numerical-correctness claim from structural
   proofs alone.

## Execution route

POST-BENCH per FIRE.md (staged, inert): the 01_creusot_dot_f64 driver gains
this tool matrix at fire time; this doc is its config source of truth.
Salad routing for any batch matrix stays fail-closed (owner-gated top-up).
