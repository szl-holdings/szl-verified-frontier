---
pass: pass07_determinism
status: DEFINED (receipt pending unless noted)
---

Runs the certificate path N=3 repeated times on the frozen example and measures receipt sha stability across repeats (identical sha required for the same input, toolchain, and platform).
Fail-closed: any sha drift on identical inputs fails the pass and is filed as a finding, not waved through.
Not yet executed; queued in the audit PR checklist.
Frozen interface manifest: audit/d/pass03-10-manifest.md (seat-approved 2026-12-01; advisory NO-GO gaps resolved as recorded there).
