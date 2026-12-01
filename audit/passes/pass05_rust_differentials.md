---
pass: pass05_rust_differentials
status: EXECUTED 2026-12-01: receipt audit/receipts/szl-verified-frontier/pass05_rust_differentials.json (all_ok true, base 4c934a21e6e5). dot 40/40 bit-exact; tmm 361 pts max dev 5.55e-16, 0 tol fails. Closes INV-008.
---

Re-runs the dot_f64 differential (40 fixed vectors, bit-exact) and the coffee_tmm_1d 361-point differential; records tolerance outcomes and certified-band agreement on both sides.
Fail-closed: any mismatch beyond the stated tolerance fails the pass; bit-exact counts are forensic only where the contract says so.
Not yet executed; queued in the audit PR checklist.
