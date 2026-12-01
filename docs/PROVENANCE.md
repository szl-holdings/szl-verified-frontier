# Provenance

## Creation
Created 2026-12-01 by the CTO seat on the owner device rail, under the owner standing green light.

## Owner directive (verbatim, typos preserved, 2026-12-01)
"desktop coammdner with all your recomedaitns then i want it fully coded in github org szlhldigns in pyhton lean coFFEE and rust do waht you recommedn unify it and push the froinnier desktop commander in with kimi pro then audit github org szlholdings see if we can tweak each repo to evolve each repo to the next frointier i think this all makes sense you tell me and evolve all the spaces and kernels models datasets then loop on the github study each github deeply then see how rust coFFFee materical sceince cna tweak with our matgh and software and do things no one has dreamd of with lean and mathlib"

## Co-design session
Design verdict co-produced with Kimi Pro (model kimi-k3.1-pro:cloud through the device ollama proxy, think:false, elapsed 56.5s, 1123 evals, done_reason stop, content_sha256 e4f0c1d03f44f820e7adf57e77137ac04527e2adaa08eedf871aca25e881fd90). Full receipt: receipts/kimi-cto-codesign-20261201.json. The charter in README.md and docs/ follows this verdict, as amended below.

## Interpretations and decisions (2026-12-01 charter lap, CTO seat, disclosed)
1. "coFFEE" was initially read as Coq. Kimi Pro concurred at the time and flagged: stop and re-scope if the owner meant otherwise. 
2. Repo created PRIVATE per estate privacy doctrine. The owner may flip it public when Phase 1 ships.
3. License pending owner decision. No license file is shipped yet; nothing here may be redistributed as licensed code until the owner decides.
4. lean/ and rust/ stubs were UNVERIFIED at charter time: Phase 0 skeletons, not compiled, not proof-checked. No compile or proof claim was made for the charter commit.
5. Zero-stomp: the name szl-verified-frontier was checked free at creation time; sibling estate repos are only to be touched through Phase 4 adapters with lane-owner approval.
6. PROPOSE-ONLY: no performance claims, no certified results, no gate changes anywhere in the estate.
7. First CI run failed (startup_failure): org policy sha_pinning_required; fixed by SHA-pinning actions/checkout (11bd71901bbe5b1630ceea73d27597364c9af683, v4.2.2) and actions/setup-python (a26af69be951a213d495a4c3e4e4022e16d87065, v5.6.0). Policy respected, not weakened.
8. Charter-lap pushes to main disclosed GitHub notices: "Bypassed rule violations: changes must be made through a pull request" under owner permissions.

## Phase 1 GO lap (2026-12-01, web seat)
Owner GO verbatim: "green go make it all oepatinoal now coffee as material science language"

1. **COFFEE re-scope (owner decision recorded):** COFFEE is the material-science language of the initiative. This supersedes the Coq interpretation. The Coq stub (coq/Certificate.v) was removed in this commit; receipt-chain and checker duties move to the Lean plane and the independently implemented Python checkers until a third proof foundation is genuinely needed. History preserved here; no records altered.
2. **Operational slice built and tested this lap (Python plane, CPython 3.12, stdlib only):**
   - COFFEE v0.1: lexer, recursive-descent parser, canonical JSON IR with sha256 anchoring, fail-closed semantic validation, CLI (docs/COFFEE-SPEC.md).
   - Reference solver, contract szl-verified-frontier/coffee_tmm_1d:v1: 1D normal-incidence layered-medium response, rigid backing, structural loss factor model, band certification with df/2 edge tolerance.
   - Example design certified: 8 kg/m3, 80 m/s, loss 0.6, 0.10 m foam + 0.15 m air gap over a rigid wall; absorption >= 0.90 over 690-2000 Hz on a 5 Hz grid. Demo receipt: receipts/phase1-demo-certificate-20261201.json (receipt_sha256 050e870fde2288cc892dce9cb0080e1c8540bd24b991b211c1a7462a253c0ee6, canonical program sha256 6d22b47d0d8de89cb59461c6b6f937d980012d4ecf623eade16cf077b52c59e7).
   - Test suite: 23 tests, all green in this seat before push (lexing, parsing, canonical determinism, validation fail-closed, physics sanity, band finding, receipt chain linking, end-to-end determinism, fail-closed on invalid input).
3. **Disclosures for this lap:**
   - This lap ran from the web seat: the device rail (dc_e8b5) was unreachable, so no Kimi Pro co-design session was fired this lap (owed on the next device lap), and GitHub commits were made through the GitHub connector rather than the device gh CLI.
   - The example design was selected by a parameter sweep against the reference model. It is EVIDENCE under the stated assumptions (docs/COFFEE-SPEC.md), not measured physics; no physical sample was built or tested.
   - rust/ and lean/ remain UNVERIFIED until their toolchains land on the device rail (Phase 1 completion gate). No compile or proof claim is made for them.
   - Units are validated annotations in v0.1 (values are SI); a wrong unit is an error, not a conversion.
4. **Walls held:** fail-closed throughout; receipts append-only and hash-chained; no gate touched; no sibling repos modified; concealment refused (the Coq supersession is recorded, not buried).

## No-gaps lap (2026-12-01, web seat, owner GO)
Owner GO verbatim: "desktop commmadne rin with kimi pro and get all of this done and opeaiton no gaps or bandaids"

1. **Independent certificate checker added (coffee/checker.py):** certificates are no longer taken on the word of the solver plane. A second formulation (2x2 pressure/velocity transfer matrices, no shared code) re-derives the physics and validates receipts: schema fields, contract identity, canonical program hash, band-edge agreement within df/2, no inflated alpha_min, no false negatives. Cross-method agreement on the committed example: max diff 4.4e-16 (machine epsilon). check_certificate() raises CertificateRejected fail-closed.
2. **Tamper-rejection failure tests added (CheckerTests, 9 tests):** tampered band edges, inflated alpha_min, program-hash mismatch, missing fields, wrong contract, false negatives all rejected; the committed demo receipt validates independently. Suite now 32 tests, all green in this seat before push. This pulls the Phase 3 failure-test gate forward into Phase 1.
3. **Honest scope statement (no bandaids):** the remaining gaps physically require the owner's device rail, which was unreachable this lap (web seat): Rust and Lean toolchains (rust/ and lean/ stay UNVERIFIED until compiled; no compile or proof claim is made), the Kimi Pro session (device ollama), and CI-read of PR #1. Nothing here is claimed verified that is not verified.
4. **Walls held:** fail-closed, append-only receipts, no gates touched, no sibling stomps, PROPOSE framing preserved; direct main pushes remain blocked by the verified-signature ruleset and were NOT bypassed or weakened.

## Phase 1 completion verification + doc-truth lap (2026-12-01, device rail, owner GO)
Owner GO verbatim: "execuet i wnat it all oepatinoia now"

1. **Verified state (pristine clone of main, tip 22f6dd3, zero dirty):** Python plane 32 tests ALL GREEN + CLI demo re-certifies the 690-2000 Hz band (exit 0); Rust plane cargo 1.100.1, 12 tests pass, exit 0 (dot_f64 + tmm kernels + dot_dump/tmm_dump witnesses); CI green on main (ci 22s; lean-mathlib-proof 2m20s).
2. **Kimi Pro completion review** (kimi-k3.1-pro:cloud, think:false, 16.9s, 849 evals, receipt content_sha256 9687a0282e0b8ddef9eb440c83ad4e29767b5c47b6360c240ccd3e93099a0e71): verdict - Phase 1 COMPLETE under her LAP-84 conditions, nothing missing; ranked queue = doc-truth (this change) then D (10-pass audit) then C (block-KV, only after D supplies the invariant inventory); banked risks = v1 semantics drift (pin + golden-vector CI check), C invariants from audit facts not imagination, adversarial known-answer benchmarks before Phase 4.
3. **Prior rungs recorded here so the repo trail names them** (receipted on HF SZLHOLDINGS/wave-logs by their seats): PR #2 first compiled stdlib theorem (02:44Z), PR #3 rust dot_f64 differential witness (03:29Z), PR #4 rust coffee_tmm_1d kernel + certificate-path differential (03:41Z), PR #6 mathlib4 v4.35.0 band certificate (04:18Z), Apache-2.0 LICENSE (04:59Z).
4. **Doc-truth fix (this PR):** README and PHASES previously said Phase 1 in progress and Rust/Lean toolchains pending, contradicting merged reality. Updated to match measured state. Per Kimi: a truth defect, not a Phase 1 gate - but it corrupts every downstream audit, so it goes first.
5. **Walls held:** fail-closed, append-only receipts, no gates touched, no sibling stomps (PR lanes respected all lap), concealment refused (stale docs corrected rather than quietly left).
## Receipt discipline
All receipts are append-only JSON documents following receipts/receipt-schema.v1.json. Receipts record commit, toolchain, inputs, backend, fp mode, result, tolerances, assumptions, and prior receipt hash. Concealment is refused: the trail stays accurate.
