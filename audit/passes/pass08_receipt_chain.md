---
pass: pass08_receipt_chain
status: DEFINED (receipt pending unless noted)
---

Validates szl-receipt/v1 chain integrity across the committed receipts (prior_receipt linking, hash consistency) and re-runs the tamper-rejection suite.
Fail-closed: any broken link or accepted tampered certificate fails the pass.
Not yet executed; queued in the audit PR checklist.
Frozen interface manifest: audit/d/pass03-10-manifest.md (seat-approved 2026-12-01; advisory NO-GO gaps resolved as recorded there).
