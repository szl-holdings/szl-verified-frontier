# Quartet threat model (v1, 2026-12-22)

Scope: the quartet evidence chain (source -> manifest -> binding -> receipt -> verifier). Format: asset / threat / mitigation / residual risk. Inspired by in-toto and SLSA threat framing (see research/leader-register.yaml); no compliance claim is made.

## 1. Source integrity
- Threat: code built from a non-canonical checkout; stale or fabricated SHA.
- Mitigation: manifest and binding record the exact protected-main commit, re-read at execution time; dirty checkouts produce HOLD receipts (SOURCE_DIRTY), never PASS.
- Residual: a compromised protected branch; owner-gated merges and branch protection are the control; not further mitigated in-repo.

## 2. HF binding integrity
- Threat: HF artifact drifts from the pinned source; a binding is edited to match new bytes (or vice versa).
- Mitigation: G3 (declared SHA), G4 (hash parity), frozen snapshots never edited (LAP266 rule: publish a new declaration receipt instead); MANIFEST sha256 recorded at declaration time.
- Residual: declaration and binding authored by the same seat (self-attested); recorded machine-readably in limitations.provenanceIndependence; an independent publisher/referee separation is owed.

## 3. Receipt forgery and tampering
- Threat: forged signature; post-signing mutation; key substitution.
- Mitigation: Ed25519 over a domain-prefixed canonical payload; signature.value excluded but algorithm/key_id signed; key_id = sha256(SPKI); registry with validity windows and revocation; independent verifier re-implements everything.
- Residual: private key theft (file must be 0600, non-symlink, outside the repo); registry forgery (registry is owner-controlled; its provenance is an owner process).

## 4. Dishonest status
- Threat: PASS claimed without evidence; NOT_RUN dressed as success.
- Mitigation: derive_status never defaults to PASS; verifier's check_status_honesty rejects PASS with non-PASS stages, dirty source, UNKNOWN license, or missing parity; tests cover each lie.
- Residual: a stage reporting PASS without having run requires replay evidence; replay gates are specified but NOT yet executed — this is why overall status is HOLD.

## 5. Supply chain (dependencies and CI)
- Threat: dependency confusion; unpinned actions; secret leakage.
- Mitigation: actions are SHA-pinned per org policy; secret scan (gitleaks) and trivy run on every push; SBOM workflow exists; the receipt package is stdlib+cryptography only.
- Residual: SLSA-style platform-attested provenance is not yet end-to-end; no SLSA level is claimed.

## 6. Disclosure and privacy
- Threat: private fields leak through published receipts.
- Mitigation: v1 signs the exact distributed artifact; the disclosure block records publication intent as JSON Pointers; private data simply does not enter receipts.
- Residual: redacted-but-verifiable views are NOT supported in v1 (a commitment scheme is a future, separately-reviewed change).

## 7. Execution-time attacks
- Threat: revocation during execution; duplicate delivery; worker death mid-stage.
- Mitigation: key validity checked at verify time with --at-time; stage receipts carry started/ended times; recovery must be idempotent and link a new receipt to the failed attempt (runbook).
- Residual: revocation-during-execution tests are owed (failure-injection matrix, NOT_READY).
