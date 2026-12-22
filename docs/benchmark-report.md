# Quartet benchmark report (v1, 2026-12-22)

Measured on the device seat (Windows, Python 3.12.10, cryptography 50.0.2, CPU-only) before the rail degraded; CI re-measures on a clean ubuntu runner every push (step summary carries the fresh numbers).

| suite | tests | result | duration |
| --- | --- | --- | --- |
| scripts/test_quartet_receipts.py (canonical vectors, sign/verify, tamper, revocation, honesty) | 14 | PASS | ~0.03 s |
| scripts/test_quartet_verifier.py (independence, pinned schema, verdicts incl. subprocess runs) | 6 | PASS | ~1.9 s |
| scripts/test_quartet_integration.py (11 scenarios incl. real kill/resume) | 11 | PASS (pre-hardening) | ~5.7 s |
| scripts/test_quartet_hf_binding.py (python -S, offline fixtures) | 12 | PASS | <0.1 s |

Notes: the integration suite's cost is dominated by the real kill/resume subprocess sleeps and verifier subprocess spawns - by design, not waste. Raw float outputs are absent from these suites (integer/string assertions only), so float-mode divergence is not a factor here; the differential harnesses in ci.yml carry the float tolerance contracts (40 dot_f64 vectors, 41 LIP cases, 361-point TMM grid). No GPU was used. Numbers are recorded as measured, not tuned.
