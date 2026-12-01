# Frozen interface manifest: OUROBOROS Phase 2 D passes 03-10

Seat-approved 2026-12-01 (Vibe seat acting under owner delegation; audit lane
`audit/d-pass03-10`, repo `szl-holdings/szl-verified-frontier`).

Kimi Pro advisory design (kimi-k3.1-pro:cloud, receipt
`C:/SZL/kimi_lane/pass03_10_design_20261201.json`, content_sha256
`3688a27a9ec756a129cd4ad90e37fd734548a3b693581a2bac71eed528b8bc2b`, prompt_sha256
`eff1f3a78dd67a0c1ae29b3f8d27450550ea37634cf4463fa2e4e933692d54c2`) returned
**design_ok NO-GO**: implementation was blocked until the exact CLI, checker,
differential, validator, Lake, and canonicalization interfaces were inspected
and frozen, and until the listed contradictions were resolved by the seat.
Advisory rulings never gate, but this NO-GO was honored the same way PR #9's
was: nothing below was implemented before this manifest froze the interfaces.
Every "discovered" fact below was measured on device `betterwithage`
(2026-12-01); nothing was invented.

## 1. Discovered, frozen interfaces (blocking-gap resolutions)

| Interface | Discovered form (frozen) |
| --- | --- |
| COFFEE CLI | `python -m coffee.cli <file> [--program NAME] [--prior SHA256] [--out receipt.json]`; exit 0 on certify, exit 2 with `CERTIFY_FAILED <ExcClass>: <msg>` on stderr; no partial `--out` file on failure |
| Canonicalization | `coffee.canonical.canonical_bytes(tree)` = `json.dumps(canonical_form(parse(src)), sort_keys=True, separators=(",",":"))`; canonical sha256 of the frozen example `examples/multilayer_absorber.coffee` = `6d22b47d0d8de89cb59461c6b6f937d980012d4ecf623eade16cf077b52c59e7` (matches the committed phase-1 demo certificate) |
| Independent checker | `coffee/checker.py` has **no CLI** (discovered). Frozen driver: `audit/tools/run_checker.py --receipt R --source S`; exit 0 valid / 3 rejected / 4 IO-usage; structured JSON verdict on stdout |
| Differentials | `python tests/differential/differential_dot_f64.py --receipt OUT` and `python tests/differential/differential_tmm_1d.py --receipt OUT`; both internally `cargo build` the witness binaries; expected outcomes frozen from `ci.yml` acceptance blocks: dot `(40, 40, [], "DIFF_GREEN", "40a95d81a98ef607", "40a95d81a98ef607")`; tmm `("DIFF_GREEN", 361, 263, 0, True, True)`; tolerances frozen in the committed scripts (tmm TOL=1e-12 absolute) and never edited by the harness |
| Cargo | `C:\Users\steph\.cargo\bin\cargo.exe` (not on PATH; full-path invocation). **No `rust/Cargo.lock` is committed** (measured), so the advisory `--locked` is not applicable; recorded honestly, `cargo build --manifest-path rust/Cargo.toml --bins` is used. In-process `os.environ["PATH"]` prepend makes bare nested `cargo` resolve for the differential scripts (measured probe: direct, nested-child, and explicit-env forms all rc=0 after prepend) |
| Lake | stdlib plane `lean/` (`lake build`, lib `SzlVerifiedFrontier`, module `SzlVerifiedFrontier.Basic`); mathlib plane `lean-mathlib/` (`lake build`, lib `SzlVerifiedFrontierMathlib`, root `SzlVerifiedFrontier.Mathlib`, mathlib rev v4.35.0). Oleans resolved from the measured build layout `<plane>/.lake/build/lib/lean/<lib>/<Module>.olean` (glob-verified, never a guessed path). Theorem presence via compiler-resolved `#check` through `lake env lean` on a probe file in the EXTERNAL evidence dir: stdlib `SzlVerifiedFrontier.withinAbsI_self`, `SzlVerifiedFrontier.band_roundtrip`; mathlib `SzlVerifiedFrontier.withinAbsR_self`, `SzlVerifiedFrontier.band_roundtripR` (4 declarations total) |
| Phase-1 receipts | `receipts/*.json`: measured 2026-12-01, exactly ONE committed doc declares the strict `szl-receipt/v1` physics-certificate format (the demo certificate; chain via `prior_receipt`, hash = sha256 of canonical JSON of the full document incl. `created_at`; all measured priors are null - chain heads). The other five are heterogeneous provenance documents (Kimi design receipt, lean compile receipts kind `szl.lean-*-compile/v1`, differential-script receipts with `contract` fields). Pass08 validates strict docs against REQUIRED_FIELDS + prior resolution and provenance docs for parseability; the two scopes are never conflated (pass08 gap resolved). Audit receipts under `audit/receipts/` are `szl.audit.receipt/v1` and are validated by validator v2 |
| Validator | `audit/tools/validate_receipts.py` (CI gate) upgraded to **v2** in this PR-A (see section 3) |
| Recon | `gh api --include /repos/szl-holdings/<repo>[/languages|/contents]` for `<repo>` in {szl-acoustic-research, szl-muhu-frontier}; 6 frozen GET URLs, static allowlist, no dynamic URL construction |

## 2. Seat rulings on the advisory NO-GO contradictions

1. **pass07 "identical receipt sha"**: receipts contain the volatile field
   `created_at` (the only nondeterministic field of `make_receipt`), so a
   full-receipt sha can never be stable across runs. Frozen determinism
   artifact := the certificate receipt with `created_at` removed, serialized
   canonically (`sort_keys`, compact separators), sha256 over the exact bytes.
   Required identical across exactly 3 distinct process executions in 3
   distinct output directories, no retries, all raw artifacts retained. The
   per-run full-receipt sha256 values are recorded and disclosed as
   time-varying by design. `PYTHONHASHSEED=0` is recorded but never claimed as
   proof.
2. **pass08 two receipt formats / historical bases**: lane split is explicit:
   (a) audit receipts `szl.audit.receipt/v1` via validator v2; (b) phase-1
   `szl-receipt/v1` certificates via an independent chain check
   (`prior_receipt` must resolve to a committed receipt's recomputed hash).
   Historical base_commit values (pass01/02 at `8188ecb9...`) are immutable
   facts; no receipt is ever edited or regenerated (append-only).
3. **pass09 write-scope wording**: adopted interpretation: the pass09 runner
   performs ONLY the frozen GET allowlist against the target repos; it never
   writes to them, and it does not modify `audit/inventory/adapters.md` (the
   RECON_ONLY recon notes already exist from the state-discovery pass; pass09
   formalizes them into a receipt). Raw API responses are preserved in the
   external evidence dir; HTTP/404/403/rate-limit failures are blockers, never
   read as "empty metadata is fine".
4. **pass10 self-finalization**: two-stage finalization. Stage A:
   `build_summary.py` aggregates passes 01-09 (all green required) into
   `audit/receipts/summary.json` (`szl.audit.summary/v1`) BEFORE the pass10
   receipt exists; the pass10 entry carries NO receipt hash (self-reference
   prohibited). Stage B: the pass10 receipt and the summary land together;
   completion (`d_rung_complete`) is computed ONLY by `validate_receipts.py`
   from the ten committed receipts after the pass10 PR merges. A partial
   audit is never reported as done.
5. **Landing workflow (receipt issuance vs clean worktree)**: all 03-10 runs
   execute on a worktree frozen at ONE base; run outputs go ONLY to an
   external evidence dir outside the repo, so the worktree is byte-for-byte
   clean before and after every run. Receipts land later by byte-exact copy:
   PR-A (this harness, NO green receipts) then ONE PR PER PASS 03->10. All
   03-10 receipts record the same `base_commit` (enforced by
   `frozen_base.json` in the evidence dir; HEAD drift aborts the run rather
   than regenerating anything). Predecessor linkage: `previous_receipt` =
   sha256 of the passNN-1 receipt (committed, or staged in the evidence dir
   before it lands; byte-identical once committed).
6. **Abbreviated base**: the full OID of the pre-PR-A main tip
   `a9e9b9d0` was resolved and recorded as
   `a9e9b9d0e543d7b9be97852fc5953fa247387ff7`; receipts always record full
   40-hex OIDs.
7. **CRLF**: the device worktree had `core.autocrlf=true` (measured); the
   audit worktree is switched to `core.autocrlf=false` so the frozen corpus
   hashes survive checkout. The pass03 runner re-verifies every case hash
   before execution and the 03-10 gates refuse to run on a worktree with
   autocrlf enabled.

## 3. Validator v2 semantics (versioned change)

v1 required all receipts of a repo to agree on `base_commit`. v2 replaces
that with explicit hash-chain linkage: for a receipt of pass NN,
`previous_receipt.sha256` must equal the sha256 of the pass NN-1 receipt file
of the same repo, and the predecessor must be green. This is the "version the
chain/validator explicitly" the advisory demanded; the historical pass01/02
base (`8188ecb9...`) and the new 03-10 base coexist as immutable facts. v2
adds `--receipts-dir` (tamper suite / negative tests), summary validation, and
the independently computed `d_rung_complete` output. The v1 inventory checks
are unchanged.

## 4. Advisory-design deviations (measured facts, not waivers)

- `cargo build --locked` is not applicable (no committed `Cargo.lock`); the
  fact is recorded in the pass05 receipt, not hidden.
- `coffee/checker.py` has no CLI; the frozen driver adds no validation logic.
- Advisory "run 3 certificate runs, identical receipt sha" is refined per
  ruling 1 above (deterministic artifact definition), which the advisory
  itself demanded before a GO.
- Advisory q3 suggested `--bins --locked` builds by full path; the device also
  needs the in-process PATH prepend for the nested cargo invocations inside
  the committed differential scripts (probe-measured, recorded in pass05).

## 5. Pass-by-pass frozen evidence expectations

- **pass03**: 12-case malformed corpus (`audit/d/pass03-corpus/`, classes
  MEASURED by running the real CLI: 2x CoffeeSyntaxError bad tokens, 2x
  CoffeeSyntaxError unbalanced, 4x CoffeeValidationError out-of-range, 3x
  CoffeeValidationError unit errors, 1x CoffeeValidationError missing
  backing). Each case: exit 2, expected diagnostic class, no partial receipt
  file, frozen per-case sha256. Idempotence: 2 independent processes, each
  parse -> canonical bytes -> sha256 -> re-parse the emitted canonical
  artifact -> re-emit -> identical sha256, equal to the phase-1 frozen
  program hash.
- **pass04**: certify the frozen example (band 690-2000 Hz, threshold 0.9,
  program sha `6d22b47d...`), independent checker verdict parsed as structured
  JSON (never exit-only), field-level band agreement, and a negative control:
  an alpha-inflated certificate copy MUST be rejected (exit 3).
- **pass05**: frozen differential outcomes (section 1), Rust binary sha256s
  recorded, `rust_execution_proven` gate: the frozen outcomes prove the Rust
  witnesses executed (40/40 bit matches; 361-point band agreement both sides).
- **pass06**: both `lake build` lanes exit 0, job-count lines recorded as
  measured (never fabricated), oleans resolved + non-empty + hashed, 4
  compiler-resolved declarations.
- **pass07**: ruling 1.
- **pass08**: git-enumerated audit receipts; validator v2 on the committed
  tree AND on the merged committed+staged chain; phase-1 chain resolution;
  phase-1 certificate tamper rejection via the independent checker; audit
  tamper suite where every mutation (not green, not clean, bad schema, broken
  link, renamed file, bad pass id, non-hex base) is REJECTED and the
  unmutated control PASSES.
- **pass09**: section 1 + ruling 3.
- **pass10**: ruling 4.

## 6. PR-A scope (this change)

Harness v3 (`run_pass.py` passes 03-10 + `run_checker.py` +
`canonical_once.py` + `build_summary.py`), validator v2, the frozen corpus,
the negative-test suite (`audit/tests/run_negative_tests.py`, wired into
`audit.yml`), and this manifest. **No green receipts are included or implied.**
Receipts land one PR per pass, each with a fresh Kimi GO on the actual diff
before merge, under the merge-if-green doctrine.

## 7. v3.1 hardening (response to the Kimi PR13 merge-ruling NO-GO, honored 2026-12-01)

Kimi Pro ruled NO-GO on the PR-A diff (ruling receipt
`C:/SZL/kimi_lane/pr13_merge_ruling_20261201.json`, diff_sha256
`cd380b22811eff0404956e4f5d377a688fb09519ee3d451aa6174f5fa71daa20`,
content_sha256 `286217348ff8ae25836f020f1d95a5ceb590db28ac9637755f6ed05ea2b3a1c8`).
The seat honored the advisory and adjudicated each reason against the real
source before acting:

- **Verified REAL, fixed**: the frozen measurement base could self-freeze from
  an unverified HEAD on any branch. Fix: `--expect-base <40-hex sha>` is now
  MANDATORY for passes 03-10; HEAD must equal it and the checkout must be on
  branch `main` (`expect_base_enforced` gate); the harness never self-freezes.
- **Verified REAL, fixed**: validator v2 accepted recorded predecessor facts
  without cross-checking them against the actual predecessor receipt, and did
  not enforce the single frozen D base. Fix (validator v2.1):
  `previous_receipt.path` must name the actual predecessor file (committed or
  `evidence/` form), `previous_receipt.base_commit` must equal the
  predecessor's real `base_commit`, `previous_receipt.source` must be a known
  form when present, and every pass 03-10 receipt present in a repo must share
  ONE frozen `base_commit` (the frozen-base invariant of the staged-evidence
  workflow; pass01/02 historical bases are immutable facts outside the rule).
- **Verified FALSE against the source** (Kimi misread; no code change was
  needed, but the invariant is now locked by adversarial tests): the claim
  that `failed` is computed before appending the post-run tree check. In the
  actual code the `tree_unchanged_after_run` gate is appended BEFORE
  `failed` is computed and `gate()` marks every gate `required=True`, so a
  dirty post-run tree always blocks issuance. A v3.1 belt-and-braces clause
  additionally fails the pass if the tree gate is missing or not required, and
  two new tests exercise the REAL `finish_pass`:
  `finish_pass_writes_no_receipt_when_post_run_tree_dirty` (refusal) and
  `finish_pass_control_clean_tree_writes_green_receipt` (control).
- **Verified REAL (coverage gap), fixed**: the negative tests only exercised
  validator fixtures. Ten new adversarial tests now drive the REAL harness
  gates against real temporary git repositories: missing `--expect-base`,
  HEAD/expect-base mismatch, non-main checkout, dirty pre-run tree, existing
  staged receipt (append-only), plus validator v2.1 mutants: frozen-base
  violation, prev.base_commit mismatch, prev.path mismatch, prev.source
  unknown form, and a fully consistent control chain.
- **Verified, disclosed** (diff-visibility artifact, not a defect): the
  workflow keeps `permissions: contents: read` and SHA-pinned actions
  (`actions/checkout@11bd71901bbe5b1630ceea73d27597364c9e...` # v4.2.2,
  `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` # v5.6.0),
  unchanged from the merged PR #8 workflow; the PR diff only showed the added
  negative-tests step, so the pins/permissions were not visible to the
  reviewer. The pinned steps and permissions are unchanged by PR-A.

Run commands for passes 03-10 now require `--expect-base`:
`python audit/tools/run_pass.py --pass NN --repo szl-verified-frontier
--evidence-dir <ABSOLUTE external dir> --expect-base <full sha of the
post-PR-A main tip>`.

## 8. v3.2 hardening (first adversarial device run of the v3.1 suite, 2026-12-01)

The v3.1 negative suite ran on device against the real branch
(`b1787472f4e5e5afd4fc0105dbeeff630b76ed63`): 19 of 24 tests green,
5 failed. All five root causes were found by reading the real source; none
were fixed by weakening a gate.

- **REAL harness defect, fixed (3 failures)**: every git identity command
  (`status --porcelain`, `rev-parse HEAD`, `rev-parse --abbrev-ref HEAD`,
  `config core.autocrlf`, `rev-parse MERGE_HEAD`, `ls-files`) ran with
  `cwd=ROOT` (the harness's own location) instead of the invocation
  worktree. The adversarial refusal tests (real temp git repos, runner
  invoked with `cwd=<temp repo>`) therefore measured the AUDIT clone, not
  the fixture: `runner_refuses_non_main_branch` and
  `runner_refuses_dirty_tree` saw the HEAD-mismatch refusal of the wrong
  repo, and `finish_pass_writes_no_receipt_when_post_run_tree_dirty` saw a
  clean (wrong) tree and returned rc=0. v3.2: all git identity commands run
  with `cwd=os.getcwd()`; tool/build lanes stay anchored at ROOT (the
  frozen corpus). Production contract unchanged: the runner is invoked from
  the audited repo root, where cwd and ROOT coincide.
- **REAL interface defect, fixed**: `begin_pass` returned `None` SILENTLY
  when the pre-run tree was dirty, when `core.autocrlf` would translate the
  frozen corpus, or when a merge was in progress. Silence is not a
  fail-closed interface; the runner now prints the named refusal
  (containing the word `dirty` for a dirty tree) before refusing.
- **TEST fixture defect, fixed (2 failures, empty assert messages)**: the
  v2.1 mutant tests (`mutant_prev_base_mismatch_rejected`,
  `mutant_prev_bad_source_rejected`) used `build_chain`'s former second
  return value - the linkage for a hypothetical pass05 - as pass04's
  `previous_receipt`, linking pass04 to ITSELF. The validator still refused
  (fail-closed held) but on an accidental sha mismatch, so the intended
  cross-consistency rules (prev.base_commit, prev.source) were never
  exercised, and the expected rejection text was absent. `build_chain` now
  returns per-pass linkage (`prevs[pid]` = the previous_receipt recorded IN
  pid's receipt, built from its true predecessor); the mutants now target
  the real linkage and the intended rules fire.
- **Test-harness hygiene, fixed**: `run_validator` truncated output to 200
  chars; on Windows the temp path alone consumed most of the window, so
  bare substring asserts failed with EMPTY messages (no diagnostics). The
  window is 2000 chars and every bare assert now carries a message.

Post-fix expectation: NEGATIVE_TESTS_OK count=24 failed=0, validator green
on the committed tree (receipts=2, d_rung_complete=false).

## 9. v3.3 hardening (pass06 device crash at the first 03-10 chain run, 2026-12-01)

At frozen base 64cfabf4 (post-PR-A main tip), passes 03, 04, and 05 measured
green and staged receipts in the external evidence dir; pass06 crashed the
harness: the mathlib `lake env lean` declaration probe emitted byte 0x9d,
Python's subprocess reader thread (default cp1252 locale decoding on this
Windows host) raised UnicodeDecodeError and died, which left the captured
stdout as None and raised TypeError in the harness (`argument of type
'NoneType' is not iterable`). No receipt was written (fail-closed held).

Fix (no gate weakened): `run_cmd` decodes child output with
`encoding="utf-8", errors="replace"` so a decoder can never be the failure
point. Consequences, disclosed:

- The harness fix must be on main BEFORE measuring, so it lands as its own
  PR; the post-fix main tip becomes the new frozen measurement base for all
  of passes 03-10.
- The receipts staged during the aborted run (pass03/04/05 at base
  64cfabf4, harness v3.2) are DISCARDED, never committed: re-issuing them
  would split the frozen base across harness revisions. The whole 03-10
  chain is re-measured at the v3.3 tip with a FRESH evidence dir, one
  harness revision, one frozen base.
- pass01/pass02 receipts (base 8188ecb9, harness v2, PR #12) are untouched
  immutable facts; the v2.1 chain rules permit the 03-10 frozen base to
  differ from the historical 01/02 bases.

## 10. v3.4 hardening (pass08 lane-5 tamper suite invocation bug, 2026-12-01)

At frozen base 42e6dd80 (post-v3.3 tip), the re-measured chain ran passes
03-07 green (receipts staged in evidence dir v2), then pass08 failed its
tamper-suite CONTROL gate (`tamper_control_passes`). Diagnosis with a
non-issuing debug copy of the runner (hardcoded ROOT, no receipt written):

- `clone_dir` returns the REPO-LEVEL directory (`tamper/<mut>/<repo>`), but
  the validator's `--receipts-dir` mode expects the PARENT (layout
  `DIR/<repo>/*.json`). Both the control and every mutant were validated
  with `--receipts-dir` pointed at the repo-level dir, so the validator
  failed with `no receipt directories under ...` for ALL of them: the
  control was spuriously failed, and every mutant was spuriously
  "rejected" for the wrong reason. Lane 5 could never have passed.
- The same input validated green when pointed at the parent (verified
  manually and by a 20-iteration stress run, all rc=0), which localized
  the bug to the invocation path, not the validator or the fixtures.

Fix (v3.4; no gate weakened): `--receipts-dir` now receives
`clone_dir(...).parent` for the control and for every mutant, so the
control must genuinely pass and each mutation must be rejected on its own
merits. Consequences, disclosed:

- The fix must be on main before measuring, so it lands as its own PR;
  the post-merge tip becomes the frozen measurement base for all of
  passes 03-10 (third measurement lap).
- The receipts staged in evidence dir v2 (pass03..pass07 at base
  42e6dd80, harness v3.3) are DISCARDED, never committed, for the same
  one-base/one-revision reason as section 9. The full 03-10 chain is
  re-measured at the v3.4 tip with a fresh evidence dir.
- The stale in-code comment about v2 base semantics was corrected (v2.1
  ties passes 03-10 to one frozen base).

## 11. v3.5 hardening (pass09 recon gate key mismatch, 2026-12-01)

At frozen base ded8a115 (post-v3.4 tip), the third chain run measured passes
03-08 green (receipts staged in evidence dir v3), then pass09 failed its
`recon_<target>_readme_docs_present` gates for BOTH recon targets. Diagnosis
from the raw preserved evidence (pass09/raw_<target>_contents.txt):

- Both `/repos/szl-holdings/<target>/contents` GETs returned HTTP 200, and
  both parsed root listings CONTAIN `README.md` (names extracted from the
  preserved raw responses: szl-acoustic-research root includes README.md and
  docs; szl-muhu-frontier root includes README.md and docs).
- The harness stored each endpoint record under `key = suffix` (so
  `"/contents"`, `"/languages"`), but the `readme_docs_present` gate looked
  up `target_rec.get("contents")` (no leading slash). The lookup always
  missed, the gate read `readme_present=None`, and it failed closed on a
  correct 200 response. This was the first device run to ever reach the
  pass09 gates (the laps at 64cfabf4 and 42e6dd80 aborted at pass06 and
  pass08 first), so the defect had never been exercised.
- No receipt was written (fail-closed held); the failing gates printed the
  actual observed state, which is what localized the bug.

Fix (v3.5; no gate weakened): the endpoint key is normalized once at
storage time (`key = (suffix or "root").strip("/") or "root"`), so the
stored keys ("root", "languages", "contents") and every gate lookup agree
by construction. Gate names for the languages/contents endpoints change
from `recon_<t>_/languages` / `recon_<t>_/contents` to
`recon_<t>_languages` / `recon_<t>_contents`; no pass09 receipt was ever
issued under the old names, so there is no compatibility surface. The
`readme_docs_present` gate semantics are unchanged: it still requires a
parsed 200 `/contents` listing that contains README.md.

Consequences, disclosed:

- The receipts staged in evidence dir v3 (pass03..pass08 at base
  ded8a115, harness v3.4) are DISCARDED, never committed, for the same
  one-base/one-revision reason as sections 9-10. The full 03-10 chain is
  re-measured at the v3.5 tip with a fresh evidence dir (fourth
  measurement lap).
- pass01/pass02 receipts (base 8188ecb9, PR #12) remain untouched
  immutable facts.
