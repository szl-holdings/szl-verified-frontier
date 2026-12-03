module
/-
Absorb lap 2026-12-03: certified sensitivity of the propagation factor.
Leader studied: "Automatic Certified Differentiation in Lean", Ramy
Shahin, arXiv:2610.36396v1 (2026-10-26, DATAMOD preprint). Method
absorbed into the estate ("tweak to make it ours"): derivative
certificates composed from EXISTING mathlib derivative theorems only
(no bespoke rules), an explicit validity domain carried by the
certificate, machine-checked step-wise. Kimi Pro ranked this absorb
top of 5 candidates (receipt kimi_vf_absorb_ask_receipt_20261203.json),
advisory only, never gating.
Scope v1, honest: the single-layer lossless propagation factor of the
coffee_tmm_1d:v1 transfer chain, sensitivity w.r.t. layer thickness.
The full TMM response Frechet derivative over the layer-parameter
vector is the queued next rung (consumed by inverse design).
Port note: mathlib v4.35 removed Complex.abs (the complex modulus is
the norm) - this rung states unit-modulus with the norm, matching the
current public API (probed on-device, receipts vf4_probe_api.log).
-/

public import SzlVerifiedFrontier.Mathlib
public import Mathlib.Basic.Complex.Basic
public import Mathlib.Basic.Real.Basic
public import Mathlib.Analysis.Complex.Exponential
public import Mathlib.Analysis.Complex.Trigonometric
public import Mathlib.Analysis.Complex.Norm
public import Mathlib.Analysis.SpecialFunctions.Exponential
public import Mathlib.Analysis.Calculus.Deriv.Basic
public import Mathlib.Analysis.Calculus.MeanValue
public import Mathlib.Analysis.Normed.Group.Defs
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring

public section

namespace SzlVerifiedFrontier

/-- Propagation factor of a single lossless layer at wavenumber k and
thickness d: P(d) = exp(d * (I k)). The transfer-chain building block
of the coffee_tmm_1d:v1 certificate. -/
noncomputable def propagation (k d : ℝ) : ℂ :=
  Complex.exp ((d : ℂ) * (Complex.I * (k : ℂ)))

/-- Internal bridge: the algebra-smul phase argument is the plain
complex product (algebraMap on R-to-C is ofReal, by rfl). -/
private theorem exp_smul_eq (d : ℝ) (c : ℂ) :
    Complex.exp (d • c) = Complex.exp ((d : ℂ) * c) := by
  rw [Algebra.smul_def]
  rfl

/-- Step-wise derivative certificate, mathlib composition only (Shahin
method): P'(d) = P(d) * (I k), composed from hasDerivAt_exp_smul_const
over the R-to-C algebra smul; no bespoke derivative rules. -/
theorem hasDerivAt_propagation (k d : ℝ) :
    HasDerivAt (propagation k) (propagation k d * (Complex.I * (k : ℂ))) d := by
  have h := hasDerivAt_exp_smul_const (x := Complex.I * (k : ℂ)) (t := d)
  rw [← Complex.exp_eq_exp_ℂ] at h
  rw [exp_smul_eq] at h
  exact h

/-- Lossless propagation is unit-modulus: the phase factor lives on the
unit circle for every real thickness (mathlib's
Complex.norm_exp_ofReal_mul_I, applied after commuting the phase
argument into real-part form). Validity domain: all of R (the map is
entire in d, no poles, unlike the full TMM response which has
resonance poles). -/
theorem norm_propagation_eq_one (k d : ℝ) : ‖propagation k d‖ = 1 := by
  have harg : (d : ℂ) * (Complex.I * (k : ℂ)) = ((d * k : ℝ) : ℂ) * Complex.I := by
    rw [Complex.ofReal_mul]
    ring
  show ‖Complex.exp ((d : ℂ) * (Complex.I * (k : ℂ)))‖ = 1
  rw [harg]
  exact Complex.norm_exp_ofReal_mul_I (d * k)

/-- Certified sensitivity of the propagation factor: when the thickness
moves from d0 to d0 + delta, the response moves by at most k |delta|.
This is the machine-checked Lipschitz constant of the TMM building
block w.r.t. layer thickness, valid for every nominal point and every
perturbation (global validity domain). Proved by the segment MVT over
the step-wise derivative certificate with the unit-modulus bound;
both signs of delta closed, no sorry (CI sorry-gate enforced). -/
theorem propagation_sensitivity (hk : 0 ≤ k) (d0 δ : ℝ) :
    ‖propagation k (d0 + δ) - propagation k d0‖ ≤ k * |δ| := by
  have hcont : ∀ x : ℝ, ContinuousAt (propagation k) x :=
    fun x => (hasDerivAt_propagation k x).continuousAt
  have hderiv : ∀ x : ℝ, HasDerivWithinAt (propagation k)
      (propagation k x * (Complex.I * (k : ℂ))) (Set.Ici x) x :=
    fun x => (hasDerivAt_propagation k x).hasDerivWithinAt
  have hnormk : ‖((k : ℝ) : ℂ)‖ = |k| := by
    rw [Complex.norm_def, Complex.normSq_apply, Complex.ofReal_re,
      Complex.ofReal_im]
    simp only [mul_zero, add_zero]
    have hsq : k * k = k ^ 2 := by ring
    rw [hsq]
    exact Real.sqrt_sq_eq_abs k
  have hbound : ∀ x : ℝ, ‖propagation k x * (Complex.I * (k : ℂ))‖ ≤ k := by
    intro x
    rw [norm_mul, norm_mul, Complex.norm_I, norm_propagation_eq_one, hnormk,
      abs_of_nonneg hk]
    norm_num
  by_cases hδ : 0 ≤ δ
  · have hf : ContinuousOn (propagation k) (Set.Icc d0 (d0 + δ)) :=
      fun x _ => (hcont x).continuousWithinAt
    have hf' : ∀ x ∈ Set.Ico d0 (d0 + δ), HasDerivWithinAt (propagation k)
        (propagation k x * (Complex.I * (k : ℂ))) (Set.Ici x) x := fun x _ => hderiv x
    have hb : ∀ x ∈ Set.Ico d0 (d0 + δ),
        ‖propagation k x * (Complex.I * (k : ℂ))‖ ≤ k := fun x _ => hbound x
    have hmain := norm_image_sub_le_of_norm_deriv_right_le_segment
      (f := propagation k) (a := d0) (b := d0 + δ) (C := k) hf hf' hb
    have hx : d0 + δ ∈ Set.Icc d0 (d0 + δ) :=
      Set.mem_Icc.mpr ⟨by linarith, by linarith⟩
    have hres := hmain _ hx
    rw [show d0 + δ - d0 = δ from by ring] at hres
    rw [abs_of_nonneg hδ]
    exact hres
  · have hδ' : δ < 0 := lt_of_not_ge hδ
    have hf : ContinuousOn (propagation k) (Set.Icc (d0 + δ) d0) :=
      fun x _ => (hcont x).continuousWithinAt
    have hf' : ∀ x ∈ Set.Ico (d0 + δ) d0, HasDerivWithinAt (propagation k)
        (propagation k x * (Complex.I * (k : ℂ))) (Set.Ici x) x := fun x _ => hderiv x
    have hb : ∀ x ∈ Set.Ico (d0 + δ) d0,
        ‖propagation k x * (Complex.I * (k : ℂ))‖ ≤ k := fun x _ => hbound x
    have hmain := norm_image_sub_le_of_norm_deriv_right_le_segment
      (f := propagation k) (a := d0 + δ) (b := d0) (C := k) hf hf' hb
    have hx : d0 ∈ Set.Icc (d0 + δ) d0 :=
      Set.mem_Icc.mpr ⟨by linarith, by linarith⟩
    have hres := hmain _ hx
    rw [norm_sub_rev] at hres
    rw [show d0 - (d0 + δ) = -δ from by ring] at hres
    rw [abs_of_neg hδ']
    exact hres

/-- Operational certificate: if the thickness error scaled by the
wavenumber is within the tolerance err, the propagation-factor response
is within err of the nominal. Composes the sensitivity bound with the
WithinAbsR tolerance face of the estate. -/
theorem propagation_within_tolerance (k d0 δ err : ℝ) (hk : 0 ≤ k)
    (hbound : k * |δ| ≤ err) :
    ‖propagation k (d0 + δ) - propagation k d0‖ ≤ err :=
  le_trans (propagation_sensitivity hk d0 δ) hbound

example : ‖propagation 1 (0.5 + 0.1) - propagation 1 0.5‖ ≤ 1 * |0.1| :=
  propagation_sensitivity (by norm_num) 0.5 0.1

end SzlVerifiedFrontier
