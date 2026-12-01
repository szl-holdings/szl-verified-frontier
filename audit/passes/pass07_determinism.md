---
pass: pass07_determinism
status: EXECUTED 2026-12-01: receipt audit/receipts/szl-verified-frontier/pass07_determinism.json (all_ok true, base 4c934a21e6e5). Closes INV-006 (semantic-hash criterion; created_at finding recorded for C).
---

Runs the certificate path N=3 repeated times on the frozen example and measures receipt sha stability across repeats (identical sha required for the same input, toolchain, and platform).
Fail-closed: any sha drift on identical inputs fails the pass and is filed as a finding, not waved through.
Not yet executed; queued in the audit PR checklist.
