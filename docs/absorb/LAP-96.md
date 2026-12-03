# LAP 96 absorb actions

Documentation-only index of the four techniques named in Stephen's 1 Dec 2026, 7:18pm America/New_York Vibe thread (export item I34 / turn T35). This file does not run work, certify results, or authorize a merge.

Mandate, quoted:

> LAP 96 absorb actions (mathlib reuse, Creusot, coffee oracle, COFFEE families) … the ouroboros loop lane owns that execution

Evidence for the quote: `/workspace/szl-audit/vibe-export-20261203/ITEMS.md` (I34) and `turns.md` (T35). Claims in this document are labeled **VERIFIED** or **UNKNOWN**. Technique **status** is **NOT_RUN** unless a result was verified against the tree or a cited receipt.

## Execution home

**VERIFIED:** `szl-holdings/ouroboros` is archived. Its GitHub description names two canonical successors: [`szl-holdings/platform`](https://github.com/szl-holdings/platform) (agentic loops) and [`szl-holdings/szl-ouroboros`](https://github.com/szl-holdings/szl-ouroboros) (loop-tax kernel).

**VERIFIED:** the four LAP 96 techniques, and the existing study / proposal / addendum / PoC files that describe them, live in [`szl-holdings/szl-verified-frontier`](https://github.com/szl-holdings/szl-verified-frontier) on `main` at `4d9e3d2001f924935344968da11a04e5e8464346`. This index is therefore filed here. The ouroboros loop lane owns execution; this document does not transfer that ownership.

No `docs/absorb/` tree existed on that commit (**VERIFIED** absence). Related absorb / study docs already on `main` (all **VERIFIED** paths):

| Path | Role |
| --- | --- |
| `docs/STUDY_coffee_corpus.md` | COFFEE v0.1 inventory, family expansion order, NumPy oracle plan |
| `docs/SPEC_EXTENSION_coffee.md` | propose-only spec for oblique, multiband, JCA |
| `docs/ADDENDUM_coffee_jca_porous_acoustipy.md` | JCA inverse-fit method shape (acoustipy) |
| `docs/PROPOSAL_creusot_dot_f64.md` | Creusot feasibility for `dot_f64:v1` |
| `docs/ADDENDUM_creusot_dot_f64_0_15.md` | Creusot 0.15.0 pin update |
| `docs/STUDY_why3_why3find.md` | Why3 / why3find orchestration under Creusot |
| `docs/STUDY_leap_proofbench_agentic_lean.md` | agentic Lean absorb patterns |
| `docs/ARCHITECTURE.md`, `docs/PHASES.md`, `docs/COFFEE-SPEC.md` | plane ownership, phase record, language contract |
| `poc/creusot-dotf64/`, `poc/creusot-tmm-a4/` | Creusot PoC trees and workflows |

A prior leader-study absorb note also exists in other kernel repos (for example `szl-kernels` `docs/leaders-study-c2t4-absorb.md`); it covers FlashAttention / ThunderKittens / DeepGEMM, not these four techniques.

## Summary

| Technique | Primary source | Target file or module | Acceptance check | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| mathlib reuse | [mathlib4](https://github.com/leanprover-community/mathlib4) tag `v4.35.0` | `lean-mathlib/SzlVerifiedFrontier/Mathlib.lean` | pinned toolchain compiles the absorb theorems; `lean-mathlib-ci.yml` green on the absorb commit | ouroboros loop lane | predecessor theorems present on `main` (**VERIFIED** files); further LAP 96 reuse **NOT_RUN** |
| Creusot | [creusot-rs/creusot](https://github.com/creusot-rs/creusot) | `rust/src/lib.rs` (`dot_f64:v1`), then `rust/src/tmm.rs`; PoCs under `poc/creusot-dotf64/` and `poc/creusot-tmm-a4/` | pinned `cargo creusot` prove/replay exits 0 on the structural-safety obligations; independent receipt binds source, pins, and run URL; no change to `FP_MODE_DOT_F64` or public signatures | ouroboros loop lane | scaffolding on `main` (**VERIFIED** files); v1 proof deliverable **NOT_RUN**; cited CI proof verdict **UNKNOWN** this turn |
| coffee oracle | in-repo plan in `docs/STUDY_coffee_corpus.md` §5; [NumPy](https://github.com/numpy/numpy) | planned independent NumPy fixture path; staged driver named `02_numpy_oracle.py` (not in the `main` tree) | fixture carries NumPy pin, input hash, and output sha256; `coffee/solver.py` vs `rust/src/tmm.rs` vs oracle agree within stated tolerances or fail closed | ouroboros loop lane | **NOT_RUN** |
| COFFEE families | `docs/STUDY_coffee_corpus.md`, `docs/SPEC_EXTENSION_coffee.md`; method-shape pointer [acoustipy](https://github.com/jakep72/acoustipy) | spec first (`docs/COFFEE-SPEC.md` / `docs/SPEC_EXTENSION_coffee.md`), then checker (`coffee/checker.py`) and examples | each family has a checker contract before examples; fail-closed validation, canonical hashing, independent second formulation, assumptions in receipts; no family promoted without pinned oracle fixtures | ouroboros loop lane | **NOT_RUN** (spec/study docs on `main` are **VERIFIED** files; no examples or oracle results are claimed) |

## 1. mathlib reuse

**What it is.** [mathlib4](https://github.com/leanprover-community/mathlib4) is the Lean 4 mathematics library. This repo pins it at tag `v4.35.0` (`lean-mathlib/lakefile.toml` `rev = "v4.35.0"`, `lean-mathlib/lean-toolchain` `leanprover/lean4:v4.35.0`). **VERIFIED** on `main` at `4d9e3d2`.

**What we'd absorb.** Reuse mathlib's real-arithmetic and tactic infrastructure for tolerance and error-bound contracts, rather than inventing a parallel library. Already on `main` (**VERIFIED** file contents of `lean-mathlib/SzlVerifiedFrontier/Mathlib.lean`): theorems `withinAbsR_self` and `band_roundtripR`, stated directly as `|f - fNom| ≤ err`, with a comment that a device probe found no `WithinAbs` definition in mathlib4 v4.35.0. `docs/PHASES.md` records those theorems as merged via PR #6; this turn did not re-run `lean-mathlib-ci.yml`, so current CI color is **UNKNOWN**. Remaining LAP 96 work is further reuse for solver numerical assumptions and refinement proofs described in `docs/ARCHITECTURE.md` (**NOT_RUN**).

**Target.** `lean-mathlib/SzlVerifiedFrontier/Mathlib.lean`. Companion stdlib-only plane: `lean/SzlVerifiedFrontier/Basic.lean`.

**Acceptance check.** The absorb theorems compile on the pinned Lean / mathlib revisions; `lean-mathlib-ci.yml` is green on the absorb commit; no new axioms beyond what that file already uses.

**Owner.** ouroboros loop lane.

**Status.** Predecessor band-certificate theorems: present on `main` (**VERIFIED** files). Further LAP 96 mathlib reuse: **NOT_RUN**.

## 2. Creusot

**What it is.** [Creusot](https://github.com/creusot-rs/creusot) is a deductive verifier for Rust. It lowers contracts to Why3 and discharges them with SMT solvers (Z3, CVC5). `docs/ADDENDUM_creusot_dot_f64_0_15.md` cites the Creusot devlog for the 0.14.0 / 0.15.0 line and sets the PoC pin to Creusot 0.15.0 / `creusot-contracts =0.15.0`. **VERIFIED** that the proposal, addendum, Why3 study, and both PoC trees exist on `main`.

**What we'd absorb.** A static proof layer that runtime differentials cannot provide, per `docs/PROPOSAL_creusot_dot_f64.md`: structural safety first for `szl-verified-frontier/dot_f64:v1` in `rust/src/lib.rs`, then the same annotation pattern on `rust/src/tmm.rs`. Rung 1 is bit-determinism under the existing `FP_MODE_DOT_F64` pin (`f64/strict-left-to-right/no-simd/no-fma`). Rung 2 (semantic error bound vs the real-valued sum) is explicitly not promised in v1 of that proposal. The ExecutionWitness stays; static proof does not replace it.

PoC scaffolding is already in-tree under `poc/creusot-dotf64/` and `poc/creusot-tmm-a4/`, with workflows `.github/workflows/creusot-dotf64-poc.yml` and `.github/workflows/creusot-tmm-a4.yml`. A committed A4 receipt at `poc/creusot-tmm-a4/receipts/a4_receipt.json` cites CI run `https://github.com/szl-holdings/szl-verified-frontier/actions/runs/47106345442`. This turn did not re-check that run's conclusion, so the proof verdict is **UNKNOWN**.

**Target.** Production annotations on `rust/src/lib.rs`, then `rust/src/tmm.rs`. PoC and receipt paths as above; proposal text also names `receipts/` for chained Creusot receipts.

**Acceptance check.** Pinned `cargo creusot` prove/replay (as the workflow actually invokes it; the A4 README notes that Creusot 0.15.0 has no `prove` subcommand) exits 0 on the structural-safety obligations; an independent checker receipt binds source, toolchain pins, and run URL; `FP_MODE_DOT_F64` and public signatures are unchanged.

**Owner.** ouroboros loop lane.

**Status.** Scaffolding: **VERIFIED** files on `main`. V1 certified deliverable (structural safety + Rung 1 accepted as a kernel proof): **NOT_RUN**. Cited CI proof verdict: **UNKNOWN** this turn.

## 3. coffee oracle

**What it is.** An independent NumPy reference for the `coffee_tmm_1d:v1` absorption contract, planned as the third leg of a differential triangle: `coffee/solver.py` vs `rust/src/tmm.rs` vs the oracle (`docs/STUDY_coffee_corpus.md` §5). Primary sources: that study, and [NumPy](https://github.com/numpy/numpy). `docs/SPEC_EXTENSION_coffee.md` names the staged post-bench driver `02_numpy_oracle.py` (device post-bench, or Salad per routing rulings). That filename was not present in the `4d9e3d2` tree or in a workspace search (**VERIFIED** absence here; **UNKNOWN** whether a copy exists only on the laptop).

**What we'd absorb.** Pinned-NumPy hashed reference outputs: no RNG; grids derived deterministically from band statements; relative tolerance `1e-12` for alpha values and `df/2` for band edges, matching the existing checker; any mismatch is a loud failure, never a tolerance widening.

A separate A8 propose-only PR is intended to re-home the staged COFFEE examples / NumPy oracle runner to GitHub Actions on branch `chakana/a8-actions-oracle`, so nothing runs on the laptop. Search of open PRs for `a8-actions-oracle` in `org:szl-holdings`, and of that exact branch name in `szl-verified-frontier`, `szl-ouroboros`, `platform`, `szl-platform`, and `frontier-unification`, on 3 Dec 2026 (America/New_York) found none (**VERIFIED** absence at search time). Link the A8 PR here if it later exists.

**Target.** The planned fixture / oracle path in the study. In-tree legs today: `coffee/solver.py`, `rust/src/tmm.rs`. The named driver `02_numpy_oracle.py` is not on `main`.

**Acceptance check.** Fixture JSON records generator version, NumPy pin, input fixture hash, and output sha256; all three legs agree within the stated tolerances or fail closed; once A8 lands, the runner does not execute on the laptop.

**Owner.** ouroboros loop lane.

**Status.** **NOT_RUN**. The plan is documented; this index claims no oracle results.

## 4. COFFEE families

**What it is.** Staged expansion families of SZL's COFFEE material-science language (Composition Of Fluids, Films, Elements and Environments; `docs/COFFEE-SPEC.md`). This is not [qtm-iisc/CoFFEE](https://github.com/qtm-iisc/CoFFEE). Primary sources for the absorb list: `docs/STUDY_coffee_corpus.md` and `docs/SPEC_EXTENSION_coffee.md`. Fixed order:

1. `coffee_tmm_oblique` — incidence angle as a hashable band-program parameter; same 2x2 TMM algebra as `coffee_tmm_1d:v1`.
2. `coffee_multiband` — third-octave / octave aggregation and a four-frequency-average metric, with ISO 266 preferred frequencies pinned (gated on 1).
3. `coffee_jca_porous` — Johnson-Champoux-Allard porous parameters as a material model, with a pinned inverse-fit contract (`docs/ADDENDUM_coffee_jca_porous_acoustipy.md`). Method shape only is taken from [acoustipy](https://github.com/jakep72/acoustipy); acoustipy's results and code stay theirs (gated on 1+2).

**What we'd absorb.** The checker contracts and (only after the spec extension is merged and `postbench/receipts/spec_extension_landed.json` exists) the example programs and oracle fixtures for those three families. `docs/SPEC_EXTENSION_coffee.md` keeps the `03_coffee_examples` driver inert until that gate. v0.1 already has one certified positive example, `examples/multilayer_absorber.coffee` (**VERIFIED** file and spec citation); that is the existing language, not a new family.

**Target.** Spec first: `docs/COFFEE-SPEC.md` and `docs/SPEC_EXTENSION_coffee.md`. Then checker extensions in `coffee/checker.py`, and the proposed example names in the study (`coffee_tmm_oblique.coffee`, `coffee_multiband.coffee`, `coffee_jca_porous.coffee`).

**Acceptance check.** Each family has a checker contract before any example is authored; fail-closed validation, canonical hashing, an independent second formulation, and assumptions carried in receipts all still hold; no JCA (or later) promotion without pinned oracle fixtures and reproducibility hashes.

**Owner.** ouroboros loop lane.

**Status.** **NOT_RUN**. Spec and study documents are on `main` (**VERIFIED** files). This index claims no new examples and no family-oracle results.

## Guards

- Doc-only. No kernel, DSL, workflow, or example changes in the pull request that adds this file.
- No merge, no self-approval. Execution stays with the ouroboros loop lane.
- Do not invent results. Update a row's status only when a receipt or a green check on a named commit is verified.
