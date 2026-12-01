module
/-
Phase 2 rung: REAL band certificate on mathlib4 (tag v4.35.0).
Contract: szl-verified-frontier/coffee_tmm_1d:v1 band certification with the
df/2 edge tolerance, stated on the reals as the analytic companion of the
exact integer plane in lean/SzlVerifiedFrontier/Basic.lean (Phase 1).
Co-designed with Kimi Pro (kimi-k3.1-pro:cloud via ollama, think:false,
receipt kimi_vf_mathlib_design_receipt_20261201); seat hardened per her
hand-off gate: closed (non-strict) tolerance everywhere, explicit
|f - fNom| <= err form. PROBED AND SETTLED ON DEVICE: mathlib4 v4.35.0
has NO WithinAbs definition (def/abbrev/structure grep over the full
Mathlib tree: zero matches), so the plane is stated directly in the
closed absolute-value form Kimi recommended.
Separate lake project (lean-mathlib/) so the stdlib-only fast lane
(lean/ + lean-ci.yml) never pays the mathlib fetch cost.
-/

public import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum

public section

namespace SzlVerifiedFrontier

/-- Contract band lower edge, 690 Hz, on the real plane. -/
def bandLoR : ℝ := 690

/-- Contract band upper edge, 2000 Hz, on the real plane. -/
def bandHiR : ℝ := 2000

/-- df/2 edge tolerance on the real plane; df in Hz. -/
noncomputable def tolR (df : ℝ) : ℝ := df / 2

/-- Nominal (error-free) in-band bin on the real plane. -/
def inBandR (fNom : ℝ) : Prop :=
  bandLoR ≤ fNom ∧ fNom ≤ bandHiR

/-- Edge-tolerant in-band membership for a measured bin centre on the
real plane: the band widened by the df/2 edge tolerance. -/
def inBandTolR (f df : ℝ) : Prop :=
  bandLoR - tolR df ≤ f ∧ f ≤ bandHiR + tolR df

/-- Tolerance predicate on the reals: f approximates fNom within absolute
error err. Closed (non-strict) by design: the df/2 edge tolerance at the
band edges 690 / 2000 is an inequality, so the strict ball face would
lose the endpoint cases. -/
def WithinAbsR (f fNom err : ℝ) : Prop :=
  |f - fNom| ≤ err

/-- Reflexivity of the tolerance predicate (baseline sanity). -/
theorem withinAbsR_self (r err : ℝ) (herr : 0 ≤ err) :
    WithinAbsR r r err := by
  unfold WithinAbsR
  simp only [sub_self, abs_zero]
  exact herr

/-- Edge-tolerance roundtrip on the reals: if the nominal bin is in band
and the measured bin is within err <= df/2 of it, the measured bin
satisfies the edge-tolerant band predicate. This is the Real face of the
df/2 edge tolerance in the coffee_tmm_1d:v1 certificate, companion to
the omega-closed integer roundtrip in Phase 1. -/
theorem band_roundtripR {f fNom df err : ℝ}
    (hdf : 0 ≤ df)
    (herr : WithinAbsR f fNom err)
    (he : err ≤ tolR df)
    (hband : inBandR fNom) :
    inBandTolR f df := by
  obtain ⟨hLo, hHi⟩ := hband
  obtain ⟨hNeg, hPos⟩ := abs_le.mp (le_trans herr he)
  have hTol : 0 ≤ tolR df := by
    unfold tolR
    exact div_nonneg hdf (by norm_num)
  unfold inBandTolR bandLoR bandHiR tolR at *
  constructor <;> linarith

/-- The measured endpoints of the certified example (690 Hz and 2000 Hz
grid edges with df = 5 Hz) satisfy the edge-tolerant predicate on the
reals. -/
example : inBandTolR 690 5 ∧ inBandTolR 2000 5 := by
  constructor <;>
    (unfold inBandTolR bandLoR bandHiR tolR; norm_num)

end SzlVerifiedFrontier
