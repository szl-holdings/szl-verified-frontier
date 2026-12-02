# COFFEE spec extension: oblique, multiband, JCA porous (propose-only)

Lap: massive-compute 2026-12-02, rank C1 of Kimi ruling MASSCOMP-GATED-GO
(nonce KIMI-MASSCOMP-20261202-d90f3b, receipt content_sha256 c925da65...).
Documentation-only. Required before any COFFEE example expansion (the
spec-extension-before-examples guard, PR #30 study + FIRE.md). No code, no
examples, no results claimed.

## Scope

Extends COFFEE-SPEC.md semantics with the three staged expansion cases from
docs/STUDY_coffee_corpus.md (PR #30), in fixed order:

### 1. coffee_tmm_oblique (accepted)
- Oblique-incidence transfer matrices: incidence angle theta as an explicit
  band-program parameter with a canonical, hashable representation.
- Accepted because: same 2x2 TMM composition algebra as the existing
  coffee_tmm_1d:v1 contract; angle enters as a parameter, not a new
  composition rule.
- Checker obligation: independent 2x2 matrix composition on the oblique
  chain, same fail-closed mismatch semantics as the normal-incidence
  checker.

### 2. coffee_multiband (accepted, gated on 1)
- Third-octave and octave-band aggregation of narrow-band results, plus a
  four-frequency-average (FFA) metric, with band edges pinned in the spec
  (ISO 266 preferred frequencies) so aggregation is reproducible.
- Accepted because: aggregation is a pure post-processing fold over the
  existing result grid; no solver change.
- Rejected in this extension: fractional-octave and user-defined band
  schemes (defer; they add a spec surface without a checker contract).

### 3. coffee_jca_porous (accepted, gated on 1+2)
- Johnson-Champoux-Allard porous parameters (porosity, tortuosity, viscous
  + thermal characteristic lengths) as a material model producing effective
  density/bulk-modulus TMM layers.
- Inverse-fit contract per docs/ADDENDUM_coffee_jca_porous_acoustipy.md
  (PR #31): fixed synthetic impedance-tube traces, parameter bounds,
  optimizer seeds, convergence tolerances, pinned-NumPy hashed reference
  outputs.
- Rejected in this extension: poroelastic (Biot) coupling, anisotropy,
  temperature-dependent parameters (each needs its own checker contract;
  deferred with the PR #30 study).

## Provenance obligations
- Synthetic and public data only. No private datasets, no impedance-tube
  measurements from third parties without written permission, no credentials
  or run metadata from other lanes.
- Every reference output carries: generator version, NumPy pin, input
  fixture hash, seed, tolerance, and output sha256.

## Non-claims
- This document specifies; it certifies nothing. No absorption numbers, no
  oracle results, no example correctness. The oracle execution stays staged
  (device post-bench 02_numpy_oracle.py, or Salad per routing rulings).
- The 03_coffee_examples driver stays INERT until this extension lands
  (merged) AND the spec_extension_landed receipt exists.

## Merge gate for the 03 driver
03 fires only when: (a) this document (or its successor) is merged, and
(b) postbench/receipts/spec_extension_landed.json exists on the device,
recording the merged commit sha of this doc.
