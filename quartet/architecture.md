# Quartet architecture (v1, 2026-12-22)

Status: PROPOSED. This document describes the architecture the quartet is being built toward; the manifest records what exists today (overall HOLD).

## Canonical order

    protected GitHub main -> immutable manifest -> HF revision -> runtime -> receipt

Protected main is authoritative (payload rule 1). Everything else is derived and must carry the SHA of its source. The binding (docs/quartet-hf-binding.json) is the alignment instrument between GitHub and HF; the manifest (quartet/manifest.yaml) is the inventory instrument; the receipt (szl.quartet.receipt.v1) is the evidence unit.

## The four components (measured, not assumed)

| component | plane | responsibility |
| --- | --- | --- |
| py-orchestration (python/szl_verified_frontier, 5 files) | control/evidence glue | orchestration, block-KV cache, Lean linkage, receipt emission, reference implementations |
| rust-kernels (rust/, 8 files) | compute | dot_f64, TMM 1D, LIP write kernels with differential witnesses |
| lean-theorems (lean/ + lean-mathlib/, 14 files) | formal contracts | stdlib theorem plane; mathlib4 v4.35.0 band certificates (LipWrite, Sensitivity) |
| coffee-language (coffee/ + docs/COFFEE-SPEC.md, 11 files) | domain | material-science language, canonical JSON IR, certificates, checker, solver |

## Four planes

1. **Control plane** — identity (actor), delegation (granted_by/scope/expiry), authorization (policy hash + decision), signing-key registry with validity windows and revocation, admission (Blackwell lease gates), rollback targets. Exists today as receipt fields + key registry + runbooks; runtime enforcement is NOT_READY.
2. **Evidence plane** — receipt v1 (signed Ed25519, domain-prefixed canonical payload), trace graph (trace_id/parent_trace_id), replay bundles, disclosure policy (v1 signs the exact distributed artifact; redaction-inside-signed-artifacts is not supported until a commitment scheme is added).
3. **Compute plane** — CPU baseline is the existing CI suites; the Blackwell lane is opt-in only after the admission gates (exact-head CI green, lease + non-overlap, VRAM/disk/temperature floors, synthetic smoke, CPU/GPU semantic parity, interruption/resume, tamper rejection, independent replay, signed admission receipt).
4. **Product plane** — NOT_READY. Contract: the frontend consumes only a versioned, signed read model produced by the backend; it renders PASS, HOLD, UNKNOWN, and NOT_READY distinctly and never implies readiness beyond the signed backend state.

## Receipt verification model

Well-formed, authentic, and PASS are separate verdicts: an authentic receipt can honestly report HOLD or FAIL. The independent verifier (verifier/verify.py) never imports the producer, re-implements the normative canonicalization, pins its own schema copy by hash, and treats missing data as a named INVALID reason.

## Alignment rule

Any stale or missing binding, unauthorized visibility, or private-data leak is HOLD. The quartet HF targets are receipt datasets (wave-logs, szl-frontier-covenant), not component mirrors; component mirrors on HF would be a separate, owner-gated decision.
