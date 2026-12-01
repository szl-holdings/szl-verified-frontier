# D-to-C Handover - block-KV rung C (rung 1, PR 1 of 4)

Status: PROPOSE-ONLY. No behavior change in this PR. Owner merges.

## What rung D measured (complete)
All passes 01-10 are receipted green at the frozen base 26bf6eebc29e756b1d3e37268965f3a4a3635d2d (short 26bf6eeb) and landed on main via PRs #15-#26. The validator v2.1 computes d_rung_complete=true from the committed receipts (receipts=10, inventory_entries=8, all blocking_for_C invariants witnessed).

## What rung C inherits
1. Every C invariant must be derived from observed behavior recorded in landed receipts. state-invariants.json (KV-001..KV-008) cites the receipt and exact check names for every witnessed invariant. KV-008 (cache-on vs off bit-identical) is explicitly labeled design_target_not_yet_witnessed: no cache exists yet, and the invariant may only be marked witnessed after the PR#3 differential harness measures it.
2. The cache-key finding (INV-006, cross-corroborated by two independent D chains): raw receipt hashes include the volatile created_at and differ across repeat runs BY DESIGN; artifact/semantic hashes are stable. Block-KV cache keys must therefore derive from the artifact hash with volatile fields excluded; raw receipt hashes are forbidden as cache keys. Encoded in blockkv.schema.json and KV-004.
3. Frozen measurement discipline: explicit --expect-base enforcement, one frozen base for the rung, blob-not-worktree pinning (autocrlf-aware), append-only receipts.

## Stacked propose-only strategy (per Kimi ruling DTX14-BLOCKKV-1200Z-7c2e91, confirmed on the local degraded advisory rail DTX15-CRUNG1-1620Z-b3f7a2)
- PR#1 (this PR): handover + schema + invariant list + pinned manifest. Data and docs only.
- PR#2: cache differential harness + adversarial KATs + golden vectors.
- PR#3: minimal cache implementation, cache-OFF by default, enabled only after the PR#2 differential proves bit-identical cache-on vs off.
- PR#4: Lean/runtime linkage.
Never self-merged; each rung lands only after the previous one is owner-merged.

## Parallel evidence
A second, independent D chain (dc lane, device betterwithage) executed the same passes at its own base 4c934a21 with all 10 receipts green and INV-006/007/008 closures; its PR#14 was closed superseded with disclosure and its receipts are published at wave-logs mesh/2026-12-01/ouroboros/dtx14-d-passes-blockkv-gate/ (15 files, sha-exact readback). Its INV-006 measurement independently corroborates the main-chain finding.

## Rail disclosure
The cloud Kimi rail (kimi-k3.1-pro:cloud) returned 401 for all seats at ~16:15Z (sibling seat hit the same); the confirmation advisory for this PR ran on the local degraded rail (kimi-estate-ops:latest) and is recorded with an imperfect nonce echo. Advisory never gates; the design authority is the prior cloud ruling plus the owner green light.
