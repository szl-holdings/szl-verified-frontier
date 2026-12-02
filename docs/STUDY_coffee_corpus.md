# Source-verified study: the COFFEE corpus (v0.1)

Status: study document, PROPOSE-ONLY. Authored under Kimi Pro ruling STAGED-GO-LPBench-Protected
(nonce KIMI-RUSTCOFFEE-20261202-8e41b7), honoring the prior condition that COFFEE example expansion
comes ONLY after source-verified study. Source-verified against szl-verified-frontier main
(d2c20df6) on 2026-12-02. No examples are authored by this document.

## 1. Inventory

| Component | Files | Role | Verification status |
| --- | --- | --- | --- |
| Language package | `coffee/{lexer,parser,ast_nodes,canonical,validate}.py` | DSL front end; lowers to canonical JSON IR whose hash anchors the receipt chain | fail-closed; unit-tested via pass03 corpus |
| Reference solver | `coffee/solver.py` | `coffee_tmm_1d:v1`: impedance recursion, structural loss factor model, rigid backing | reference implementation |
| Independent checker | `coffee/checker.py` | second formulation (2x2 pressure/velocity transfer matrices, no shared code) + structural certificate checks | rejects tampered receipts (tests/test_coffee.py, CheckerTests) |
| Certificates | `coffee/certificate.py` | receipt emission per receipts/receipt-schema.v1.json | carries modelling assumptions |
| CLI | `coffee/cli.py`, `coffee/__init__.py` | entry points | operational |
| Spec | `docs/COFFEE-SPEC.md` | grammar, semantic constraints, solver contract, checker contract | v0.1 pinned |
| Positive example | `examples/multilayer_absorber.coffee` | layered absorber program | certified end-to-end |
| Negative corpus | `audit/d/pass03-corpus/case_*.coffee` (12 files) | bad char, unit errors, zero density/thickness, missing backing, absorption/loss-factor range, unknown statement, missing brace (EOF and mid) | all rejected fail-closed |
| Rust mirror | `rust/src/tmm.rs`, `rust/src/bin/tmm_dump.rs` | kernel mirror of the solver contract | differential receipt `receipts/rust-tmm-differential-20261201.json` |
| Lean plane | `lean/SzlVerifiedFrontier/Basic.lean`, `lean-mathlib/SzlVerifiedFrontier/Mathlib.lean` | tolerance/error-bound contracts | lands with Phase 1 completion |

## 2. What v0.1 covers

1D normal-incidence layered-medium response, rigid backing, SI units with validated annotations,
structural loss factor model (`c* = c*sqrt(1+i*eta)`), band certification as the widest contiguous
grid run above `absorption_min` with a df/2 edge tolerance.

## 3. Gap analysis (vs. acoustic-metamaterials practice)

Ordered by leverage vs. spec disruption:

1. **Oblique incidence** — angle of incidence as a first-class parameter; the impedance/transfer
   formulation generalizes without new physics; medium impedance becomes angle-dependent.
2. **Frequency-dependent loss** — v0.1's structural loss factor is constant per layer; real
   metamaterial models use frequency-dependent eta(f) or poroelastic (Johnson-Champoux-Allard)
   parameters. JCA needs 5+ new material properties and a different kernel: a contract-level
   addition, not a grammar tweak.
3. **Anisotropic/effective-medium layers** — density/bulk-modulus tensors (effective medium
   theory); requires either tensor-valued properties or per-direction scalars in the grammar.
4. **Multi-target certification** — certify several bands/targets in one program (grammar already
   allows multiple targets; solver/checker certification logic is single-widest-run today).
5. **Numerical stability for thick stacks** — transfer-matrix products grow ill-conditioned;
   the checker's global (2x2) formulation partially covers this; a stability guard or a
   scattering-matrix variant would be the honest fix, disclosed in receipts.

## 4. Expansion proposal (each requires a spec + checker extension first)

- `coffee_tmm_oblique.coffee` — angle-swept absorption; smallest extension, same kernel family.
- `coffee_multiband.coffee` — multiple simultaneous certification targets; mostly checker work.
- `coffee_jca_porous.coffee` — Johnson-Champoux-Allard poroelastic layer; biggest value, biggest
  spec cost; only after 1 and 2 have exercised the extension path.

Each extension must keep the invariants that make COFFEE trustworthy: fail-closed validation,
canonical hashing, independent checker with a second formulation, assumptions carried in receipts.

## 5. NumPy oracle plan for coffee_tmm_1d (generation deferred post-LPBench)

- Pin the exact numpy version in the fixture receipt; no RNG anywhere; grids derived from band
  statements deterministically.
- An independent numpy implementation (vectorized, different code path from coffee/solver.py)
  computes reference absorption on the fixture programs; expected outputs stored with tolerances:
  relative 1e-12 for alpha values, df/2 for band edges (matching the existing checker tolerance).
- The fixture JSON becomes the third leg of the differential triangle: coffee/solver.py vs
  rust/src/tmm.rs vs numpy oracle; any mismatch is a loud failure, never a tolerance widening.
- Budget: minutes of CPU. Still deferred while the LPBench run occupies the device.

## 6. Guards

Propose-only; owner-gated merges; no DSL or solver files modified by this study; sibling PRs #28
(audit/c/cache-differential) and #29 (passatk-evalset) verified non-overlapping with this file on
2026-12-02; examples are NOT authored here — they follow only after the spec extensions above are
ratified.
