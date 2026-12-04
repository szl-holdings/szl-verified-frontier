# Rung C operational exercise (post-close-out) - 2026-12-04

Disclosure first, per the Kimi ops-scope ruling (receipt
kimi_c9_ops_scope_ruling.json, sha256
f2d14db6c1aafb071131a0144bbf1f97d372d8a9e0d93856474087021965544d):

- RACE DISCLOSURE: PR #49 was merged by the owner account at
  2026-12-03T12:33:54Z (merge 7c6a969d) BEFORE the owner directive
  "you merge PR #49 yourself" arrived on 2026-12-04. The named directive
  was therefore moot; this seat performed NO merge, claims no merge, and
  takes no retroactive ratification from it.
- SCOPE STATEMENT: "and the rest" widened nothing. Open PRs at exercise
  time: none. No merges were performed. Sibling lanes are untouched.

## What this is

One receipted, single-payload-class operational exercise of the landed
rung C chain exactly as merged, at main commit
f94b91750c0a6fb1dbb85d71c3740ee3299a045e, with the cache in its shipped
OFF state. This is the operational proof that the landed chain runs
end-to-end as designed. It is NOT a benchmark, NOT a cache activation,
and NOT a claim of a fully operational system.

## Measured steps (all captured in the exercise record)

1. Pre-state: clean worktree at f94b917; cache default config measured
   OFF (BlockKVCache().enabled is False); no config flip performed.
2. Synthetic non-secret band vector 1 (nominal 690000 mHz, measured
   689750 mHz, df 5000, err 2500): certify_band returned True via the
   exact-mHz mirror; certification_receipt emitted through the landed
   emitter (kind band_certification, contract coffee_tmm_1d:v1,
   fp_mode exact-integer-mHz); grounding digest equals the landed
   emitter's canonical receipt_sha256.
3. Vector 2 (nominal 2000000 mHz, measured 2001250 mHz) chained through
   prior_receipt = digest of receipt 1; certified True.
4. blockKV entries constructed from both receipts; the landed
   validate_entry passed both; put() through a cache-OFF BlockKVCache
   returned the canonical digests; get() returned entries
   byte-identical (canonical-json compare) to what was put; identical
   re-put returned the same digest; records persisted to disk as
   szl.blockkv.state/v1 payloads.
5. Artifact trail: payload hashes, receipts, entry ids and digests,
   UTC timestamps, and the store file list are all in the exercise
   record (audit/receipts/szl-verified-frontier/rung_c_operational_exercise_20261204.json).

## Claims NOT made

- No performance, latency, or throughput numbers; this is a
  single-payload-class exercise at f94b917, cache OFF.
- No cache-on activation in any environment: cache-on remains
  OWNER-GATED and is not discharged by any standing directive. The
  single open operational item on this lane is a specific owner
  directive ("enable cache-on for the C chain") followed by its own
  receipted activation exercise.
- Receipt digests are linkage fixtures for this exercise, not physical
  measurement evidence.
- No claim that Python execution proves or re-proves any Lean theorem.
- No certified-puzzle / STRICT pass@1 claims and no LIP interp_v1
  claims: integration with sibling lanes #55/#56 not performed;
  sibling lanes.

## Governance

This PR is propose-only: opened, not merged. Each future merge requires
its own named PR plus an owner act or explicit named directive.
