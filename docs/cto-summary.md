# CTO summary — SZL Quartet evolution (2026-12-22)

One page, every proof artifact linked. Status: **HOLD** everywhere evidence is incomplete — that is the system working, not failing.

## Chain of custody
- Owner directive: docs/QUARTET-PAYLOAD-20261222.md (sha256 3c162cdd...) — the authorization policy hash in every receipt.
- Canonical source: szl-holdings/szl-verified-frontier @ main 0e239cc7f2292fed116c63c0b2749b1cf9e7c790 (re-read at every execution; never hard-coded from memory).
- PRs (propose-only, owner merges): #65 HF binding (HOLD pending replay) -> #66 foundation (manifest, receipt v1, verifier, leader study) -> #67 adversarial pass (this branch: integration + failure-injection matrix, ensemble-hardened).

## Proof artifacts
| artifact | where |
| --- | --- |
| Inventory + gate state | quartet/manifest.yaml (trace 796aeba0) |
| HF alignment | docs/quartet-hf-binding.json + wave-logs declaration ea45e671 (sha b77a4ba2) |
| Receipt contract | schemas/receipt-v1.json (sha cc1189c9) |
| Reference implementation | quartet_receipts/ |
| Independent verifier | verifier/verify.py (+ pinned schema copy) |
| Leader study | research/leader-register.yaml (18 entries; W3C PROV-DM honestly NOT_READ), research/leader-study.md |
| Architecture + threat model | quartet/architecture.md, docs/threat-model.md |
| Runbooks | docs/replay-runbook.md, docs/rollback-runbook.md |
| Test evidence | CI runs at each PR head; docs/failure-injection-report.md; docs/benchmark-report.md |
| Open gates | issues #67-#71 (each with blocker, owner, evidence needed, next reversible step) |

## What is VERIFIED vs what is owed
VERIFIED: inventory (38 files, 4 components), receipt v1 + verifier (cannot express a defaulted PASS), 11-scenario failure-injection matrix (pending CI green at this head), HF binding with published source declaration, leader study with recorded revisions.
OWED (each an open issue, none silently skipped): clean-machine replay execution (#67), estate signing key — owner action (#70), product plane (#69), Blackwell lane behind admission (#67/#68), PROV-DM read (#71).

## Standing truth (unchanged by any of this)
YARQA is a CPU-only research prototype, not a validated production model. The public Wink application has a deployed source-aligned build; scientific readiness is HOLD when its readiness data is stale. No claim of production, validation, or standards compliance is made anywhere in this program.
