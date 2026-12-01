---
pass: pass02_toolchain_and_builds
status: DEFINED (receipt pending unless noted)
---

Runs the three build lanes at the pinned base: python run_tests.py, cargo test --manifest-path rust/Cargo.toml, lake build in lean/ and lean-mathlib/ (elan-pinned Lean 4.35.0).
Fail-closed: any nonzero exit or missing toolchain fails the pass; no partial receipts.
Not yet executed; queued in the audit PR checklist.
