---
pass: pass03_language_fail_closed
status: DEFINED (receipt pending unless noted)
---

Runs a malformed-input corpus (bad tokens, unbalanced constructs, out-of-range parameters, unit errors) through the COFFEE CLI and requires nonzero fail-closed exits, plus canonicalization idempotence on the frozen good example (parse -> IR -> re-parse yields the identical canonical hash).
Fail-closed: any malformed input accepted, or any idempotence mismatch, fails the pass.
Not yet executed; queued in the audit PR checklist.
