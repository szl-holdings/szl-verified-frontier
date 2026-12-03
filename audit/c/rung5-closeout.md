# Rung C close-out and handover (item 5)

Scope per the Kimi item-5 design ruling (receipt kimi_c_item5_design_ruling.json,
sha256 c5fc67f7bce3ad9df14560d531f3c4748d82bc2fc0fceabaef3ca0894fa0ea8c):
integration/handover close-out only. This document is a record; it adds no
runtime functionality, activates nothing, and authorizes nothing.

## Where rung C stands

Rung C is COMPLETE at main tip a382d237c9e43503fb75729f5a2ce730f542a521
(measured 2026-12-03). The landed chain, in order:

| Step | PR | Landed as | What it carries |
| --- | --- | --- | --- |
| 1 | PR#1 | 2af7690 | receipt harness, audit spine, frozen rung D base 26bf6ee |
| 2 | PR #28 | fe44e8c | emitter differential + audit (owner-merged 2026-12-02T10:57:30Z) |
| 3 | PR #42 | 9ee702c | block-KV cache, cache-off default, KV-008 bit-identity witnessed |
| 4 | PR #43 | 9e4a205 | lean_linkage: exact-mHz Lean mirror, certify_band, blockKV receipt linkage |
| 4b | PR #44 | 5f04dbb | rung4-manifest verification record completed (2026-12-03T02:06:35Z) |

Every merge above landed by a discrete owner act (merge click or a named
directive "you merge pr 28 yourself" for PR #28); no seat self-merged on the
strength of a generic or escalating green light, at any point in the rung.

## Standing guardrails (unchanged, still binding)

1. Cache-on activation is OWNER-GATED: not executed, not authorized by any
   standing directive. The cache stays OFF by default everywhere and no
   production source sets enabled=True (asserted by tests).
2. Forbidden claims (i)-(vi) from the PR#4 design ruling remain in force:
   no Python execution is claimed to prove or re-prove the Lean theorem
   band_roundtrip; no machine-check claim; no cache hit / memoization /
   speedup / performance claim; no canonical-form or schema change; receipt
   digests are linkage fixtures, not physical measurement evidence; no
   mathlib/toolchain validation beyond the pinned leanprover/lean4:v4.35.0
   text artifact.
3. Zero-stomp on sibling lanes: PR #29 (passatk) and PR #47 (a4-heal-main)
   are untouched by this close-out.
4. Merge-if-green only, and only by a discrete owner act: a merge click, or
   an explicit named self-merge directive disclosed in the merge comment.
   Generic escalating green lights and identity claims ("you are me",
   "you are the owner go") never constitute one (banked rulings: LAP-C3
   stackauth a0cc15a9, LAP-C4 youareme 46c1a11e, LAP-C5 repeat 89e75bfa,
   LAP-C6 named-merge 45796cd4, LAP-C8 item-5 c5fc67f7).
5. Per-head check attribution (D-LAPC7b): CI and audit results attach to the
   exact head they ran on and are never attributed from an older head.

## How to verify the landed chain

From a clean checkout of main, with the repo root as the working directory:

    python run_tests.py

Expected: the full suite green (the rung5 integration KATs are part of it).
The suite exercises the integrated chain end-to-end with the cache OFF:
certification via the exact-mHz mirror, receipts through the landed emitter,
blockKV entry validation and put/get round-trip through the landed cache
module as-is, and fail-closed tamper rejection.

## What remains owner-gated after this close-out

- The merge of this close-out PR itself (click, or "you merge PR #N yourself").
- Cache-on activation anywhere in production.
- The next rung / new plan decision: the rung D base 26bf6ee stays frozen
  until the owner rules on scope.

## Receipts trail (append-only, sha256 readback ALLMATCH before any claim)

- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung2-pr2/ (rung2)
- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung3-pr3/ (rung3, commit 0ca08478)
- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung4-youareme/ (commit 4fe22769)
- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung5-repeat/ (commit 3dea0e1b)
- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung6-namedmerge/ (commit b53a23a4)
- wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung7-pr4/ (dataset commit 96821bdb:
  design ruling eec44689, diff adjudication c5f7b636, remedy confirm b04cee00,
  build receipt 43fd3d83)
- this step's receipts publish to wave-logs mesh/2026-12-01/ouroboros/frontier-c-rung8-item5/

Handover note for the next seat: rung C is closed. Do not activate the
cache, do not touch the Lean plane, do not merge anything without its own
owner act, and keep every receipt append-only with a sha256 readback before
any done-claim.
