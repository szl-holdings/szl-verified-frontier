/-
Phase 1 rung: FIRST COMPILED THEOREM (stdlib-only; no mathlib dependency).
Contract: szl-verified-frontier/coffee_tmm_1d:v1 band certification with the
df/2 edge tolerance, stated in exact integer units (milli-Hertz) so the
statement is decidable, replayable, and free of floating-point semantics.
Co-designed with Kimi Pro (kimi-k3.1-pro:cloud via ollama, think:false,
receipt kimi_vf_lean_design_20261201); seat hardened the sketch to core-only
omega-provable form. Compiled with leanprover/lean4:v4.35.0 (elan).
-/

namespace SzlVerifiedFrontier

/-- Tolerance predicate in exact integer arithmetic: `x` approximates `r`
within absolute tolerance `t`. Operational form of |x - r| <= t, chosen so
every instance closes by `omega` without mathlib. Mirrors
python within_tolerance and the rust dot_f64 replay gate. -/
def WithinAbsI (x r t : Int) : Prop := -t <= x - r /\ x - r <= t

/-- Contract band lower edge, 690 Hz, in milli-Hertz (mHz). -/
def bandLo : Int := 690000

/-- Contract band upper edge, 2000 Hz, in milli-Hertz. -/
def bandHi : Int := 2000000

/-- df/2 edge tolerance; `df` in milli-Hertz. -/
def tol (df : Int) : Int := df / 2

/-- Nominal (error-free) in-band bin. -/
def inBand (f : Int) : Prop := bandLo <= f /\ f <= bandHi

/-- Edge-tolerant in-band membership for a measured bin centre. -/
def inBandTol (f df : Int) : Prop :=
  bandLo - tol df <= f /\ f <= bandHi + tol df

/-- Reflexivity of the tolerance predicate (baseline sanity). -/
theorem withinAbsI_self (r t : Int) (ht : 0 <= t) : WithinAbsI r r t := by
  unfold WithinAbsI
  omega

/-- Edge-tolerance roundtrip: if the nominal bin is in band and the measured
bin is within `err <= df/2` of it, the measured bin satisfies the
edge-tolerant band predicate. This is the Lean face of the df/2 edge
tolerance in the coffee_tmm_1d:v1 certificate. -/
theorem band_roundtrip {f fNom df err : Int}
    (_hdf : 0 <= df)
    (herr : WithinAbsI f fNom err)
    (he : err <= tol df)
    (hband : inBand fNom) :
    inBandTol f df := by
  obtain ⟨hl, hr⟩ := hband
  obtain ⟨h1, h2⟩ := herr
  have htol : 0 <= tol df := by omega
  unfold inBandTol
  constructor <;> omega

/-- The measured endpoints of the certified example (690 Hz and 2000 Hz
grid edges with df = 5 Hz = 5000 mHz) satisfy the edge-tolerant
predicate. -/
example : inBandTol 690000 5000 /\ inBandTol 2000000 5000 := by
  constructor <;> (simp only [inBandTol, tol, bandLo, bandHi]; omega)

end SzlVerifiedFrontier