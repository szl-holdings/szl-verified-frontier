# COFFEE v0.1 — the material-science language

COFFEE (**C**omposition **O**f **F**luids, **F**ilms, **E**lements and **E**nvironments) is the material-science language of szl-verified-frontier. It is a small declarative language for specifying material systems: materials, layered stacks, frequency bands, and certification targets. A COFFEE program lowers to a canonical JSON IR whose hash anchors the receipt chain; the verified solver plane consumes it and emits evidence per receipts/receipt-schema.v1.json.

Owner directive (2026-12-01): "make it all operational now **coffee as material science language**". This supersedes the earlier Coq reading of "coFFEE"; see docs/PROVENANCE.md.

## Design rules

1. **Fail-closed.** Any lexical, syntactic, semantic, or physical violation raises; partial results are never emitted.
2. **Deterministic.** Same source → same canonical hash → bit-identical solver output. No RNG, no threading, fixed iteration order, double precision.
3. **Canonical.** Comments, whitespace, unit spellings (beyond validation), and declaration order do not affect the hash.
4. **Honest units.** v0.1 values are SI; units are validated annotations, not conversions. A wrong unit is an error, not a silent bug.
5. **Certificates are evidence, not truth.** Every receipt carries the modelling assumptions; see the hard rules in docs/ARCHITECTURE.md.

## Grammar (v0.1)

```
file       := statement* EOF
statement  := material | stack | band | target | program
material   := 'material' NAME '{' prop* '}'
stack      := 'stack' NAME '{' ( layer | backing )* '}'
band       := 'band' NAME '{' prop* '}'
target     := 'target' NAME '{' prop* '}'
program    := 'program' NAME '{' prop* '}'
layer      := 'layer' NAME NUMBER [unit]
backing    := 'backing' ':' NAME          # colon form; 'rigid' only in v0.1
prop       := NAME ':' value [',']
value      := NUMBER [unit] | NAME
```

- `#` starts a line comment.
- Properties are comma-optional: a following `NAME ':'` unambiguously starts the next property.
- Units are whitelisted per property (`kg/m3` for density, `m/s` for sound_speed, `m` for thickness, `Hz` for band edges); dimensionless properties accept no unit.

## Semantic constraints (validated, fail-closed)

- every numeric input must be a finite binary64 value; exponent notation that overflows (for example `1e309`) is rejected during semantic validation
- material: `density > 0`, `sound_speed > 0`, `0 <= loss_factor <= 2`
- stack: at least one layer, `thickness > 0`, every material declared, `backing: rigid` only
- band: `f_min > 0`, `f_max > f_min`, `points` is an integer in `[2, 100000]`; the upper bound prevents unbounded grid allocation
- target: `0 < absorption_min <= 1`
- program: medium/stack/band/target must all be declared; at least one program must exist
- canonical JSON serialization rejects NaN and infinities; neither solver formulation emits a result when an intermediate or final numerical value is non-finite

## Solver contract: szl-verified-frontier/coffee_tmm_1d:v1

1D normal-incidence layered-medium response, rigid backing:

- layer j: `Z_j = rho_j * c_j*`, `c_j* = c_j * sqrt(1 + i*eta_j)` (structural loss factor model), `k_j = 2*pi*f / c_j*`
- input impedance recursion back-to-front; rigid backing gives `-i*Z_c*cot(k*d)` for the last layer
- absorption `alpha = 1 - |(Z_s - Z_0)/(Z_s + Z_0)|^2`, `Z_0` the medium impedance
- band certification: widest contiguous grid run with `alpha >= absorption_min`; band edges carry a `df/2` resolution tolerance in the receipt

The Python plane (coffee/solver.py) is the reference implementation. The Rust kernel mirrors this contract; differential tests land with the Rust toolchain. Lean/mathlib owns the tolerance/error-bound contracts; the Lean toolchain lands with Phase 1 completion.

## Independent checker

coffee/checker.py validates every certificate through a second, independent formulation (2x2 pressure/velocity transfer matrices, no shared code with the solver's impedance recursion) plus structural checks: schema fields, contract identity, canonical program hash, band-edge agreement within the declared df/2 tolerance, no inflated alpha_min, no false negatives. check_certificate() raises CertificateRejected fail-closed; the test suite proves tampered receipts are rejected (tests/test_coffee.py, CheckerTests).

## CLI

```
python -m coffee.cli examples/multilayer_absorber.coffee --out receipt.json
python -m coffee.cli file.coffee --program NAME --prior <prior-receipt-sha256>
```

Exit 0 with a certificate receipt; exit 2 fail-closed with no partial receipt.

## Example

examples/multilayer_absorber.coffee: a light slow-foam layer (8 kg/m3, 80 m/s, loss 0.6, 0.10 m) over a 0.15 m air gap in front of a rigid wall certifies absorption >= 0.90 over 690-2000 Hz on a 5 Hz grid (361 points). Evidence: receipts/phase1-demo-certificate-20261201.json.
