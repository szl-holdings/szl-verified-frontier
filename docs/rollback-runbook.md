# Rollback runbook (v1, 2026-12-22)

Goal: any promotion can be reverted to the previous exact revision, and the rollback readback is verified before the change is called done.

## Scope
- GitHub: the canonical revert target for this program is main@0e239cc7f2292fed116c63c0b2749b1cf9e7c790 (the protected head this evolution branch was cut from). Stacked PRs revert in reverse order.
- HF: the quartet targets are receipt datasets. The frozen willay snapshot (mesh/2026-12-19/willay-quartet-dataset/) is never edited; corrections are new receipt paths. Rollback for a declaration is: publish a superseding declaration receipt naming the prior one (never delete history).
- Runtime: no product-plane deployment exists; when one does, its rollback target must be recorded in the manifest before deploy and tested in a maintenance window.

## Steps
1. Before promotion: record previous_binding, previous HF revisions, and previous manifest in the binding/manifest rollback blocks. No previous state = no promotion (initial states stay HOLD).
2. On revert: git revert to the exact prior commit (never a forward-fix masquerading as rollback); for HF, revert the dataset repo to the exact prior revision if a card/file was changed (LAP266 changed no target files, so no HF rollback is owed there).
3. Readback: re-read the artifact at the prior revision and hash it; the readback hash must equal the recorded prior hash byte-for-byte.
4. Record the rollback as a NEW receipt linked by parent_trace_id to the promotion receipt; a rollback without a receipt did not happen.
5. Report: a rollback is complete only when the readback receipt verifies VALID.

## Rules
- Rollback is tested before it is needed (the test matrix includes a rollback readback fixture).
- Never bulk-delete artifacts as rollback; revert revisions, keep history.
- A rollback that cannot verify readback is an incident, not a rollback; it escalates to the owner.
