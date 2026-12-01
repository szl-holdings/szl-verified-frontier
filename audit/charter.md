# Phase 2 D - 10-pass per-repo audit charter

Scope: szl-holdings/szl-verified-frontier (primary). Read-only reconnaissance of the Phase 4 target repos szl-acoustic-research and szl-muhu-frontier happens in pass09 only, marked RECON_ONLY; adapter work needs lane-owner approval.

Pinned base at charter time: 6ae73c7db24d5eb2c74d954dceae14d96b927437 (main, 2026-12-01).

Rules (fail-closed):
1. A pass without a machine-readable receipt does not exist. Receipts are written only by audit/tools/run_pass.py after every required check exits 0 on a clean worktree; a failed run writes no receipt.
2. Receipts are append-only; they are never edited or regenerated over.
3. Every invariant in audit/inventory/invariants.json cites a source receipt and a verification method; an assumed invariant marked blocking_for_C without an explicit open_question fails validation.
4. D is measurement-only: no solver changes, no block-KV design work, no adapter code in the target repos. C-relevant ideas live only as blocking notes in the inventory.
5. audit/tools/validate_receipts.py runs in CI on every change to audit/; a receipt with all_ok=false, a schema violation, or a cross-receipt inconsistency fails the build.

The 10 passes:
- pass01 provenance_and_doc_truth: HEAD commit, tree-clean state, tool versions (python, cargo, rustc required; elan/lean/lake probed), LICENSE presence, README/PHASES doc-truth greps, receipt inventory presence.
- pass02 toolchain_and_builds: python run_tests.py, cargo test, stdlib lake build, mathlib lake build; exit codes captured.
- pass03 language_fail_closed: malformed-input corpus through the COFFEE CLI (nonzero exits required) and canonicalization idempotence on the frozen example.
- pass04 solver_contract: coffee_tmm_1d:v1 band certificate re-run on the frozen example; independent checker agreement.
- pass05 rust_differentials: dot_f64 40/40 bit-exact; coffee_tmm_1d 361-point differential; tolerance outcomes recorded.
- pass06 lean_planes: stdlib and mathlib theorem presence, olean assertions, theorem names.
- pass07 determinism: repeated-run determinism of the certificate path (receipt sha stability across repeats).
- pass08 receipt_chain: szl-receipt/v1 chain integrity; tamper-rejection suite green.
- pass09 phase4_recon: read-only repo metadata for szl-acoustic-research and szl-muhu-frontier; adapter seams noted RECON_ONLY.
- pass10 phase4_readiness: inventory validation, blocking_for_C audit, summary aggregation; the rung is complete only when all 10 receipts exist and invariants.json validates.

Design authority: Kimi Pro advisory 2026-12-01 (cloud route, think:false, content_sha256 c07ab83ee7c082129d291586b56d4726661e3148cb0c207fb77dbd5fa23ee20f; verdict: D before C, because C needs the measured invariant inventory D produces). Advisory only; never gating.
