# Quartet failure-injection report (v1, 2026-12-22)

Suite: scripts/test_quartet_integration.py (11 scenarios). Machine-readable results: the suite emits szl.quartet.integration-results.v1 (CI writes it to the step summary on every run).

Verification chain (fail-closed, honestly ordered):
1. Pre-hardening suite ran on the device seat: 11/11 scenarios PASS (including the real killed-subprocess interruption/resume), after the delegation-expiry semantic check was added and re-verified (receipts 14/14, verifier 6/6).
2. Ensemble review (Kimi Pro kimi-k3.1-pro + glm-5.3-flash via ollama, 2026-12-22) hardened six scenarios; the device rail died mid-lap before the hardened suite could run locally.
3. Therefore the AUTHORITATIVE verification of the hardened suite is GitHub CI at the exact pushed head. The PR records the CI run ID and conclusion. If CI is red, this report is void and the matrix is NOT_DONE, not passed.

## Scenarios and pass conditions
| # | scenario | pass condition |
| --- | --- | --- |
| 01 | trace propagation | one trace id across three verifier-VALID receipts |
| 02 | delegation attribution | expiry before stage end detected by BOTH producer and verifier (DELEGATION_EXPIRED_AT_EXECUTION) |
| 03 | mid-run revocation | key valid pre-revocation, KEY_REVOKED post-revocation |
| 04 | stale SHA | adjudicator HOLD with STALE_OR_MISSING_COMMIT |
| 05 | wrong HF binding | adjudicator HOLD with named MISSING_REVISION |
| 06 | tamper detection | positive control VALID; one-byte input change alters the hash; post-signing receipt mutation breaks the signature |
| 07 | duplicate delivery | identical redelivery is a no-op; same-id-different-content is REJECTED loudly (replacement attack); reverse-order delivery yields the same projection |
| 08 | worker death + recovery | the SUPERVISOR (not the dead worker) records FAIL/WORKER_KILLED with downstream NOT_RUN; the recovery receipt links by predecessor digest and verifies PASS |
| 09 | named NOT_RUN failures | network_loss/timeout/disk_pressure/gpu_loss stages yield HOLD, resumed receipt derives PASS |
| 10 | selective disclosure | RFC 6901 pointers resolve, ~0/~1 escapes resolve, out-of-range pointer is rejected |
| 11 | real interruption/resume | a genuinely killed subprocess resumes from its checkpoint; the iteration counter proves resumption (not a restart) and outputs match the straight run |

## Ensemble rulings incorporated
- Kimi Pro: a killed worker cannot truthfully emit its own FAIL receipt (supervisor records it); matching outputs alone do not prove resumption (iteration counter added); pointer resolution needs escape and out-of-range negative controls; missing evidence and contradictory evidence are tested separately.
- glm-5.3-flash: ledger needs content-derived identity, uniqueness on receipt_id, loud rejection of same-id-different-content, and reverse-order delivery as a projection; evidence must be written before the ledger row advances (the checkpoint does this).

## Explicitly not covered this pass
- GPU loss is simulated (named NOT_RUN stage), not executed on hardware: the Blackwell lane is behind admission gates and no GPU was touched.
- Sustained disk pressure and real network partitions under load: named-stage simulation only; hardware-level injection is a compute-lane job.
- The signing key in all scenarios is ephemeral; production receipts await the estate key (issue #70).
