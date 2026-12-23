# SZL QUARTET — FRONTIER EVOLUTION PAYLOAD (owner directive, 2026-12-22)

For: Dev + CTO. Owner: Stephen Lutar / SZL Holdings.

Mission: Make the Quartet a coherent, testable, source-aligned product system. Study the strongest public work in production ML, scientific discovery, provenance, evaluation, and secure supply chains; extract principles, not code or branding; then improve SZL using our own software, mathematics, receipts, and governance. Do not claim "production," "validated," "groundbreaking," or standards compliance until the gates pass.

## Non-negotiable rules
1. Canonical source: protected GitHub main is authoritative. Hugging Face, PyPI, Cloudflare, demos, and local checkouts are derived artifacts.
2. No copying: use public papers, documentation, APIs, and repositories only within their licenses. Record URL, author, license, revision, date read, and the specific principle adopted. Never copy proprietary code, private weights, credentials, or unpublished material.
3. Evidence first: every claim must point to a commit, test log, receipt, artifact hash, or public source.
4. Fail closed: missing identity, revision, permission, checksum, dependency lock, or test evidence means HOLD, never "best effort."
5. Blackwell only for GPU work: use the admitted SZL Blackwell lease. Never use the laptop as a substitute. No duplicate launch, no killing active owners, no paid-resource change, and no training until admission gates pass.
6. Human approval: no visibility changes, external emails, destructive cleanup, production deploy, or merge of a control-plane/security change without explicit approval.
7. Quartet scope: inventory the four actual components from the repository manifest before implementation. Do not invent component names or silently substitute a different system.

## Required leader-study register
research/leader-register.yaml: for every source record leader, organization, artifact, URL/DOI, revision/date, license, problem solved, mechanism, evidence standard, failure mode, transferable principle, SZL adaptation, rejected idea, reviewer, receipt. Core set: Google production ML guidance and Rules of ML; Hidden Technical Debt in ML Systems; ML Test Score; Materials Project docs/API; DeepMind GNoME; W3C PROV model and overview; in-toto; SLSA provenance/build requirements; NIST AI RMF; Frazer Pearce public computational astrophysics (frazerpearce.github.io, FoF, TimeLord; methodology comparison only, no collaboration or endorsement claims); SZL's own public artifacts (governed-receipt-spec, szl-khipu, yarqa-argo-receipts, szl-science-gate-studio, vgl-cold-replay, wink-observatory, and the two public Spaces). Add further leaders only after the same evidence/license record exists. "All leaders" means an auditable search log and inclusion criteria, not an unprovable claim of reading the entire internet.

## Quartet architecture
One manifest: quartet/manifest.yaml (quartet_id, schema_version, four component IDs and responsibilities, canonical repo + exact protected-main SHA each, language/runtime and locked dependencies, API/schema version, input/code-tree/model/kernel/config/output hashes, owner/agent/delegation/authorization records, trace_id and parent_trace_id, HF repo/revision, PyPI package/version, deployment and rollback targets, privacy classification and reason, test matrix and gate state). Four explicit planes: control (identity, delegation, permissions, leases, revocation, admission, rollback), evidence (canonical receipts, signatures, hashes, trace graph, replay bundle, disclosure policy), compute (CPU baseline, optional Blackwell lane, telemetry, checkpoint/resume), product (Python API/backend + thin frontend on a versioned signed read model; UI must display PASS, HOLD, UNKNOWN, NOT_READY distinctly and never imply readiness beyond signed backend state).

## Minimum receipt schema
schemas/receipt-v1.json + Python reference implementation: szl.quartet.receipt.v1 with receipt_id, trace_id, parent_trace_id, actor, delegation, authorization, source, inputs, environment, stages, metrics, parity, signature (Ed25519), disclosure, status. A receipt is not valid if any required hash, signer, actor, delegation, or authorization field is absent.

## Test and gate matrix
Per component: clean install from lockfile; unit, integration, API contract, schema, property, negative tests; lint, type check, dependency audit, secret scan, CodeQL-equivalent scan; deterministic CPU replay; malformed-input and permission-denial tests; migration/rollback test; docs example test; SBOM and provenance attestation. Quartet integration: four-component contract test; trace propagation across boundaries; identity/delegation attribution; revocation during execution; stale-revision and wrong-HF-binding tests; tamper detection for input/code/output/receipt; replay from a clean machine; selective-disclosure verification; independent verifier that does not import the producer; frontend/backend contract test; failure injection (network loss, worker death, disk pressure, GPU loss, timeout, duplicate delivery); idempotent recovery with a new receipt linked to the failed attempt. GPU/Blackwell lane: CPU default, CUDA opt-in only after exact-head CI green, active lease + non-overlap, VRAM/disk/temp floors, synthetic smoke, CPU/GPU semantic parity, interruption/resume, tamper rejection, independent replay, signed admission receipt. Raw float hashes may differ only with declared tolerance AND semantic pass; never hide numeric divergence. Release gates: no open P0/P1; exact commit tested; reproducible build; signed receipt + SBOM; rollback target tested; public/private boundary reviewed; operator runbook complete; runtime readback matches manifest.

## Evolution loop (five documented passes)
Pass 1 Inventory; Pass 2 Leader comparison; Pass 3 Implement (smallest reversible change, tests before behavior, patch receipt); Pass 4 Adversarial verification (failure injection, security review, replay, parity, load, rollback, independent verifier); Pass 5 Release review (manifest vs GitHub/HF/PyPI/runtime, exact SHAs, docs, signed PASS or HOLD; HOLD is a successful safety outcome when evidence is incomplete). No pass may silently change the experiment, scorer, held-out data, or preregistered decision rule.

## Repository and HF alignment
GitHub main -> immutable manifest -> HF revision -> runtime -> receipt. docs/quartet-hf-binding.json: GitHub repo/SHA, HF repo/revision, build-info source SHA, component hashes, generated-at, visibility and license, parity result, rollback revision. Stale/missing binding, unauthorized visibility, or private-data leak is HOLD. No bulk-publishing of private models/datasets. No merge of a generated binding until exact-head CI and human review pass.

## Dev execution order
1 inventory + manifest; 2 one issue per missing gate; 3 receipt/trace/delegation library + independent verifier; 4 component contract tests; 5 Python backend + typed API; 6 thin frontend read model; 7 CI/security/SBOM/provenance workflows; 8 CPU replay + adversarial tests; 9 Blackwell admission request only after CPU gates; 10 HF/PyPI aligned from protected Git SHA; 11 deploy only through reversible observed maintenance window; 12 report table of VERIFIED, UNKNOWN, BLOCKED, NOT_READY. Never convert UNKNOWN into PASS.

## Required deliverables
research/leader-register.yaml; research/leader-study.md; quartet/manifest.yaml; schemas/receipt-v1.json; quartet_receipts/ package; verifier/ independent verifier; docs/architecture.md; docs/threat-model.md; docs/replay-runbook.md; docs/rollback-runbook.md; docs/quartet-hf-binding.json; SBOM, license report, benchmark report, signed release receipt; one CTO summary with links to every proof artifact.

## Definition of done
The Quartet is "operational" only when the exact tested commit, all four component contracts, backend/frontend, CI, security gates, provenance, replay, rollback, HF binding, and runtime readback all agree. Otherwise report the precise blocker and the next reversible action.

## Current SZL truth
YARQA is a CPU-only research prototype, not a validated production model. The public Wink application has a deployed source-aligned build, but scientific readiness remains HOLD when its readiness data is stale. Preserve these distinctions in every README, demo, email, and executive summary.
