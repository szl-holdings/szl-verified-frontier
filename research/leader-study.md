# Leader study (v1, 2026-12-22)

Every entry below is grounded in research/leader-register.yaml, which records the exact revision read, the license, and the specific principle adopted. "All leaders" means that auditable register plus its inclusion criteria; no claim of reading the entire internet is made. One source (W3C PROV-DM) refused automated access this pass and is recorded NOT_READ with zero principles adopted — fail-closed applies to study too.

## A. Production ML engineering (Google)
Adopted: capacity floors and telemetry as definition, not afterthought; simple measurable baselines checked continuously (training-serving skew -> our Rust/Python differential harnesses: 40 dot_f64 vectors, 41 LIP cases, 361-point TMM grid); the ML Test Score's core move — a countable per-category rubric — became our gate matrix with machine-readable receipts; Hidden Technical Debt's boundary discipline became declared inputs (uri+sha256+license) so no consumer is undeclared.
Rejected: adopting serving-stack complexity the quartet does not need; letting complexity grow before monitoring.

## B. AI-for-science (Materials Project, GNoME)
Adopted: publish methodology with the data (COFFEE certificates carry method and tolerance); the GNoME claim ladder — a computational candidate is a candidate until independently validated — is enforced in certificate text: coffee solutions are certified computations, never synthesized materials.
Rejected: scale claims; presenting computational candidates as discoveries.

## C. Provenance and supply chain (in-toto, SLSA, NIST)
Adopted: in-toto's authorize-before-work + sign-every-step + verify-at-delivery became the receipt's actor/delegation/authorization chain; SLSA's producer/platform split shaped the verifier independence contract and the honest "no SLSA level claimed" position; NIST AI RMF contributes risk vocabulary only — no compliance claim, explicitly.
NOT_READ: W3C PROV-DM (automated access blocked); no PROV principle is adopted this pass and no PROV alignment is claimed.

## D. Reproducibility (Frazer Pearce, methodology only)
Adopted: identical inputs through independent implementations as the instrument (our differential harnesses are exactly this); TimeLord's seed-reconstruction discipline became the replay rule: if a seed cannot reconstruct the artifact, the claim is void. FoF and TimeLord are MIT-licensed (2026, Frazer Pearce); nothing was copied; no collaboration or endorsement is claimed or implied.

## E. SZL's own sources
Adopted from governed-receipt-spec: verification from public artifacts alone, 60-second anonymous verify — the quartet verifier follows it (stdlib + cryptography, runs without producer on the path). From vgl-cold-replay: NOT_RUN is a verdict, never an exception. From khipu doctrine: no manufactured green; stale evidence is HOLD. From yarqa/wink: the Current SZL Truth block is preserved verbatim in the manifest and every doc: YARQA is a CPU-only research prototype; Wink has a deployed source-aligned build and scientific readiness HOLD when its readiness data is stale.

## Where this lands
The adopted principles are not decoration: each one is enforceable in code this branch ships (canonical vectors, NOT_RUN semantics, derive_status, honesty checks, pinned schema copy, key registry). The rejected ideas are recorded so future passes do not relitigate them without new evidence.
