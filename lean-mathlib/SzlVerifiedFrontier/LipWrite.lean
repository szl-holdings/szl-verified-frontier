module
/-
Absorb rung 2026-12-03: the LIP interp_v1 slot write, ideal form.
Leader studied: Polymathic AI, AI-Mindmeld (Latent Interconnect
Protocol), arXiv:2610.30215, repo PolymathicAI/AI-Mindmeld v1.1.0,
write rule interp_v1 from src/latent_interconnect/writes/rule.py:
u = h/|h|, v = delta/|delta|, m = (1-alpha) u + alpha v,
h' = |h| * m/|m|. Method absorbed (tweak to make it ours): the rule
is restated as pure normed-space algebra over a real normed space,
with unit x = |x|^-1 * x, so every property claimed in the official
docstring becomes a machine-checked theorem: norm preservation, the
alpha = 0 / alpha = 1 identities, the h = 0 collapse, the delta = 0
identity, and SAFE 4-factor sensitivity bounds in delta and in alpha
on explicit nonzero domains. Kimi Pro adjudicated the absorb plan and
the math flags (binding re-ask nonce
OUROBOROS-LIP-ABSORB-REREAD-20261203-9b4d1a, receipts
edge-debug/kimi_lip_absorb_receipt_20261203.json); advisory only,
never gating. Sensitivity constants are deliberately the SAFE
triangle 4-factor, not the sharp 2-factor, and no uniform bound
across all inputs is claimed.

## FLOAT GAP (disclosed, never certified away)

The official implementation clamps denominators at EPS = 1e-6 and
computes in float32/float64. On the singular set the clamped code
deviates from this ideal rule: at h = 0 with alpha > 0 it emits
EPS * unit delta rather than 0 (the docstring claim h = 0 gives 0
fails for the EPS code), and at the exact antipodal singularity
u = -v with alpha = 1/2 the clamp emits the zero vector, breaking
norm preservation there by construction. Those deviations are
pinned by the estate differential corpus: rust/src/lip_write.rs
(h_zero_disclosed_eps_deviation, exact_antipodal_singularity_pinned)
and tests/differential/differential_lip_write.py (41-case corpus,
DIFF_GREEN, f32 gap measured). A certified real-number theorem
plus a float differential test is NOT a certified float theorem.
-/

public import Mathlib.Basic.Real.Basic
public import Mathlib.Analysis.Normed.Group.Defs
public import Mathlib.Analysis.Normed.Module.RCLike.Real
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Module
import Mathlib.Tactic.Abel

public section

namespace SzlVerifiedFrontier

variable {E : Type*} [NormedAddCommGroup E] [NormedSpace ℝ E]

/-- Direction of x at unit norm. The group convention makes
unit 0 = 0 (via inv_zero and zero_smul), which reproduces the
official docstring edge semantics in exact mathematics. -/
noncomputable def unit (x : E) : E := ‖x‖⁻¹ • x

/-- Unnormalized mixture of the slot direction and the write
direction: m = (1 - alpha) u + alpha v. -/
noncomputable def lipMix (h δ : E) (α : ℝ) : E := (1 - α) • unit h + α • unit δ

/-- The LIP interp_v1 slot write: h' = |h| * unit (lipMix h δ α). -/
noncomputable def lipWrite (h δ : E) (α : ℝ) : E := ‖h‖ • unit (lipMix h δ α)

private theorem norm_ne_zero {x : E} (hx : x ≠ 0) : ‖x‖ ≠ 0 := by
  intro h
  exact hx (norm_eq_zero.mp h)

/-- Unit vectors really have unit norm, off the origin. -/
theorem norm_unit {x : E} (hx : x ≠ 0) : ‖unit x‖ = 1 := by
  rw [unit, norm_smul_of_nonneg (inv_nonneg.2 (norm_nonneg x)) x,
    inv_mul_cancel₀ (norm_ne_zero hx)]

theorem unit_zero : unit (0 : E) = 0 := by
  rw [unit, norm_zero, inv_zero, zero_smul]

/-- |h| * unit h = h for every h, including h = 0. -/
private theorem hnorm_smul (h : E) : ‖h‖ • unit h = h := by
  by_cases hh : h = 0
  · subst hh
    rw [unit, norm_zero, inv_zero, zero_smul]
  · rw [unit, smul_smul, mul_inv_cancel₀ (norm_ne_zero hh), one_smul]

private theorem norm_le_add_right (x y : E) : ‖x‖ ≤ ‖x - y‖ + ‖y‖ := by
  have h := norm_add_le (x - y) y
  have e : (x - y) + y = x := by abel
  rw [e] at h
  exact h

private theorem norm_sub_le (a b : E) : ‖a - b‖ ≤ ‖a‖ + ‖b‖ := by
  have h := norm_add_le a (-b)
  rw [norm_neg] at h
  rw [sub_eq_add_neg]
  exact h

/-! ## Definitional properties of the ideal write rule -/

/-- Norm preservation: |h'| = |h| off the singular set of the
mixture (the exact-antipodal clamp failure is a float-only
phenomenon; in exact arithmetic m = 0 is excluded by hypothesis). -/
theorem norm_lipWrite_eq {h δ : E} {α : ℝ} (hm : lipMix h δ α ≠ 0) :
    ‖lipWrite h δ α‖ = ‖h‖ := by
  rw [lipWrite, norm_smul_of_nonneg (norm_nonneg _), norm_unit hm,
    mul_one]

/-- alpha = 0 leaves the slot unchanged, for every h and delta. -/
theorem lipWrite_zero (h δ : E) : lipWrite h δ 0 = h := by
  by_cases hh : h = 0
  · subst hh
    rw [lipWrite, norm_zero, zero_smul]
  · have hu : unit (unit h) = unit h := by
      conv_lhs => rw [unit]
      rw [norm_unit hh, inv_one, one_smul]
    have hm : lipMix h δ 0 = unit h := by
      simp only [lipMix, sub_zero, one_smul, zero_smul, add_zero]
    show ‖h‖ • unit (lipMix h δ 0) = h
    rw [hm, hu]
    exact hnorm_smul h

/-- alpha = 1 writes delta's direction at the norm of h. -/
theorem lipWrite_one {δ : E} (hδ : δ ≠ 0) (h : E) :
    lipWrite h δ 1 = ‖h‖ • unit δ := by
  have hu : unit (unit δ) = unit δ := by
    conv_lhs => rw [unit]
    rw [norm_unit hδ, inv_one, one_smul]
  have hm : lipMix h δ 1 = unit δ := by
    simp only [lipMix, sub_self, zero_smul, one_smul, zero_add]
  show ‖h‖ • unit (lipMix h δ 1) = ‖h‖ • unit δ
  rw [hm, hu]

/-- h = 0 gives 0 in the ideal rule. The EPS-clamped float code
deviates here; see the FLOAT GAP section above. -/
theorem lipWrite_h_zero (δ : E) (α : ℝ) : lipWrite 0 δ α = 0 := by
  rw [lipWrite, norm_zero, zero_smul]

/-- delta = 0 with alpha < 1 leaves the slot unchanged. -/
theorem lipWrite_delta_zero {h : E} (hh : h ≠ 0) {α : ℝ} (hα : α < 1) :
    lipWrite h 0 α = h := by
  have hm : lipMix h 0 α = (1 - α) • unit h := by
    show (1 - α) • unit h + α • unit (0 : E) = (1 - α) • unit h
    rw [unit_zero, smul_zero, add_zero]
  have hnn : ‖(1 - α) • unit h‖ = 1 - α := by
    rw [norm_smul_of_nonneg (sub_nonneg.mpr (le_of_lt hα)),
      norm_unit hh, mul_one]
  have hne : (1 - α : ℝ) ≠ 0 := sub_ne_zero.mpr (ne_of_gt hα)
  have hu : unit ((1 - α) • unit h) = unit h := by
    show ‖((1 - α) • unit h)‖⁻¹ • ((1 - α) • unit h) = unit h
    rw [hnn, smul_smul, inv_mul_cancel₀ hne, one_smul]
  show ‖h‖ • unit (lipMix h 0 α) = h
  rw [hm, hu]
  exact hnorm_smul h

/-! ## Sensitivity of the write (nonzero domains only) -/

/-- Multiplicative form of the classical unit-direction bound:
unit x and unit y stay 2-close measured against |x - y|, scaled by
|x|. SAFE route (Kimi advisory): triangle-derived constant 2,
stated multiplicatively so no division lemmas are needed. -/
theorem norm_unit_sub (x y : E) (hx : x ≠ 0) (hy : y ≠ 0) :
    ‖unit x - unit y‖ * ‖x‖ ≤ 2 * ‖x - y‖ := by
  have hle1 : ‖x‖ - ‖y‖ ≤ ‖x - y‖ := by
    have := norm_le_add_right x y
    linarith [this]
  have hle2 : ‖y‖ - ‖x‖ ≤ ‖x - y‖ := by
    have h := norm_le_add_right y x
    rw [norm_sub_rev] at h
    linarith [h]
  have hsplit : ‖y‖ • x - ‖x‖ • y
      = ‖y‖ • (x - y) + (‖y‖ - ‖x‖) • y := by
    module
  have hn1 : ‖‖y‖ • (x - y)‖ = ‖y‖ * ‖x - y‖ :=
    norm_smul_of_nonneg (norm_nonneg y) _
  have hn2 : ‖(‖y‖ - ‖x‖) • y‖ ≤ ‖x - y‖ * ‖y‖ := by
    by_cases hsign : 0 ≤ ‖y‖ - ‖x‖
    · rw [norm_smul_of_nonneg hsign]
      exact mul_le_mul_of_nonneg_right hle2 (norm_nonneg y)
    · have hpos : 0 ≤ ‖x‖ - ‖y‖ := by linarith
      have hneg : (‖y‖ - ‖x‖) • y = -((‖x‖ - ‖y‖) • y) := by
        have he : ‖y‖ - ‖x‖ = -(‖x‖ - ‖y‖) := by ring
        rw [he, neg_smul]
      rw [hneg, norm_neg, norm_smul_of_nonneg hpos]
      exact mul_le_mul_of_nonneg_right hle1 (norm_nonneg y)
  have hxz : ‖x‖ ≠ 0 := norm_ne_zero hx
  have hyz : ‖y‖ ≠ 0 := norm_ne_zero hy
  have hsmul : (‖x‖ * ‖y‖) • (unit x - unit y) = ‖y‖ • x - ‖x‖ • y := by
    have e1 : ‖x‖ * ‖y‖ * ‖x‖⁻¹ = ‖y‖ := by
      rw [mul_comm ‖x‖ ‖y‖, mul_assoc, mul_inv_cancel₀ hxz, mul_one]
    have e2 : ‖x‖ * ‖y‖ * ‖y‖⁻¹ = ‖x‖ := by
      rw [mul_assoc, mul_inv_cancel₀ hyz, mul_one]
    show (‖x‖ * ‖y‖) • (‖x‖⁻¹ • x - ‖y‖⁻¹ • y) = ‖y‖ • x - ‖x‖ • y
    rw [smul_sub, smul_smul, smul_smul, e1, e2]
  have hkey : ‖x‖ * ‖y‖ * ‖unit x - unit y‖ ≤ 2 * ‖y‖ * ‖x - y‖ := by
    have hbound : ‖‖y‖ • x - ‖x‖ • y‖
        ≤ ‖y‖ * ‖x - y‖ + ‖y‖ * ‖x - y‖ := by
      have h := norm_add_le (‖y‖ • (x - y)) ((‖y‖ - ‖x‖) • y)
      rw [hn1, ← hsplit] at h
      have e : ‖x - y‖ * ‖y‖ = ‖y‖ * ‖x - y‖ := by ring
      linarith [h, hn2, e]
    have h2 : ‖x‖ * ‖y‖ * ‖unit x - unit y‖
        = ‖(‖x‖ * ‖y‖) • (unit x - unit y)‖ := by
      rw [norm_smul_of_nonneg (mul_nonneg (norm_nonneg x) (norm_nonneg y))]
    rw [h2, hsmul]
    have e2 : ‖y‖ * ‖x - y‖ + ‖y‖ * ‖x - y‖ = 2 * ‖y‖ * ‖x - y‖ := by ring
    linarith [hbound, e2]
  have hypos : 0 < ‖y‖ := norm_pos_iff.mpr hy
  have hcancel : ‖x‖ * ‖unit x - unit y‖ ≤ 2 * ‖x - y‖ := by
    have e1 : ‖y‖ * (‖x‖ * ‖unit x - unit y‖)
        = ‖x‖ * ‖y‖ * ‖unit x - unit y‖ := by ring
    have e2 : ‖y‖ * (2 * ‖x - y‖) = 2 * ‖y‖ * ‖x - y‖ := by ring
    have hkey' : ‖y‖ * (‖x‖ * ‖unit x - unit y‖) ≤ ‖y‖ * (2 * ‖x - y‖) := by
      rw [e1, e2]
      exact hkey
    exact le_of_mul_le_mul_left hkey' hypos
  rw [mul_comm (‖unit x - unit y‖) ‖x‖]
  exact hcancel

/-- Certified sensitivity of the write in the delta input (SAFE
4-factor route, advisory OUROBOROS-LIP-ABSORB-REREAD-20261203-9b4d1a):
on the explicit nonzero domain (both deltas bounded away from 0 by
r, the mixtures bounded away from 0 by mu) a change of delta moves
the written slot by at most (4 alpha |h| / (r mu)) |delta1 - delta2|.
Multiplicative statement; no uniform constant across all inputs is
claimed. -/
theorem lipWrite_sens_delta {h δ₁ δ₂ : E} {α r μ : ℝ}
    (hδ₁ : δ₁ ≠ 0) (hδ₂ : δ₂ ≠ 0)
    (hr : r ≤ ‖δ₁‖) (hrpos : 0 < r)
    (hm₁ : lipMix h δ₁ α ≠ 0) (hm₂ : lipMix h δ₂ α ≠ 0)
    (hμ : μ ≤ ‖lipMix h δ₁ α‖) (hμpos : 0 < μ)
    (hα : 0 ≤ α) :
    ‖lipWrite h δ₁ α - lipWrite h δ₂ α‖ * (r * μ) ≤ 4 * α * ‖h‖ * ‖δ₁ - δ₂‖ := by
  have hexp : lipWrite h δ₁ α - lipWrite h δ₂ α
      = ‖h‖ • (unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)) := by
    show ‖h‖ • unit (lipMix h δ₁ α) - ‖h‖ • unit (lipMix h δ₂ α)
      = ‖h‖ • (unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α))
    rw [smul_sub]
  have hn : ‖lipWrite h δ₁ α - lipWrite h δ₂ α‖
      = ‖h‖ * ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ := by
    rw [hexp, norm_smul_of_nonneg (norm_nonneg h)]
  -- the mixture difference collapses to the delta direction difference
  have hm12 : lipMix h δ₁ α - lipMix h δ₂ α = α • (unit δ₁ - unit δ₂) := by
    show ((1 - α) • unit h + α • unit δ₁) - ((1 - α) • unit h + α • unit δ₂)
      = α • (unit δ₁ - unit δ₂)
    module
  have hmn : ‖lipMix h δ₁ α - lipMix h δ₂ α‖
      = α * ‖unit δ₁ - unit δ₂‖ := by
    rw [hm12, norm_smul_of_nonneg hα]
  have hu := norm_unit_sub (lipMix h δ₁ α) (lipMix h δ₂ α) hm₁ hm₂
  rw [hmn] at hu
  have hud := norm_unit_sub δ₁ δ₂ hδ₁ hδ₂
  -- cancel mu against the mixture norm lower bound
  have hA : ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * μ
      ≤ 2 * (α * ‖unit δ₁ - unit δ₂‖) := by
    have hmono : ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * μ
        ≤ ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * ‖lipMix h δ₁ α‖ :=
      mul_le_mul_of_nonneg_left hμ (norm_nonneg _)
    linarith [hu, hmono]
  -- cancel r against the delta norm lower bound
  have hB : ‖unit δ₁ - unit δ₂‖ * r ≤ 2 * ‖δ₁ - δ₂‖ := by
    have hmono : ‖unit δ₁ - unit δ₂‖ * r ≤ ‖unit δ₁ - unit δ₂‖ * ‖δ₁‖ :=
      mul_le_mul_of_nonneg_left hr (norm_nonneg _)
    linarith [hmono, hud]
  -- assemble the 4 = 2 * 2 triangle product
  have hC : ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * (μ * r)
      ≤ 4 * α * ‖δ₁ - δ₂‖ := by
    calc ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * (μ * r)
        = (‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * μ) * r := by ring
      _ ≤ (2 * (α * ‖unit δ₁ - unit δ₂‖)) * r :=
          mul_le_mul_of_nonneg_right hA hrpos.le
      _ = 2 * (α * (‖unit δ₁ - unit δ₂‖ * r)) := by ring
      _ ≤ 2 * (α * (2 * ‖δ₁ - δ₂‖)) := by
          have inner : α * (‖unit δ₁ - unit δ₂‖ * r)
              ≤ α * (2 * ‖δ₁ - δ₂‖) := mul_le_mul_of_nonneg_left hB hα
          have outer : (2 : ℝ) * (α * (‖unit δ₁ - unit δ₂‖ * r))
              ≤ 2 * (α * (2 * ‖δ₁ - δ₂‖)) :=
            mul_le_mul_of_nonneg_left inner (by norm_num)
          exact outer
      _ = 4 * α * ‖δ₁ - δ₂‖ := by ring
  rw [hn]
  have s4 : (‖h‖ * ‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖) * (r * μ)
      = ‖h‖ * (‖unit (lipMix h δ₁ α) - unit (lipMix h δ₂ α)‖ * (μ * r)) := by
    ring
  have s5 : 4 * α * ‖h‖ * ‖δ₁ - δ₂‖ = ‖h‖ * (4 * α * ‖δ₁ - δ₂‖) := by ring
  rw [s4, s5]
  exact mul_le_mul_of_nonneg_left hC (norm_nonneg h)

/-- Certified sensitivity of the write in the interpolation
coefficient (SAFE 4-factor route): on the explicit nonzero domain
the slot write moves by at most (4 |h| / mu) |alpha1 - alpha2|. The
sharp 2-factor bound of the advisory is NOT claimed here; the
triangle route gives 4. -/
theorem lipWrite_sens_alpha {h δ : E} {α₁ α₂ μ : ℝ}
    (hδ : δ ≠ 0)
    (hm₁ : lipMix h δ α₁ ≠ 0) (hm₂ : lipMix h δ α₂ ≠ 0)
    (hμ : μ ≤ ‖lipMix h δ α₁‖) (hμpos : 0 < μ) :
    ‖lipWrite h δ α₁ - lipWrite h δ α₂‖ * μ ≤ 4 * ‖h‖ * |α₁ - α₂| := by
  have hexp : lipWrite h δ α₁ - lipWrite h δ α₂
      = ‖h‖ • (unit (lipMix h δ α₁) - unit (lipMix h δ α₂)) := by
    show ‖h‖ • unit (lipMix h δ α₁) - ‖h‖ • unit (lipMix h δ α₂)
      = ‖h‖ • (unit (lipMix h δ α₁) - unit (lipMix h δ α₂))
    rw [smul_sub]
  have hn : ‖lipWrite h δ α₁ - lipWrite h δ α₂‖
      = ‖h‖ * ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ := by
    rw [hexp, norm_smul_of_nonneg (norm_nonneg h)]
  -- the mixture difference collapses to the coefficient difference
  have hm12 : lipMix h δ α₁ - lipMix h δ α₂
      = (α₁ - α₂) • (unit δ - unit h) := by
    show ((1 - α₁) • unit h + α₁ • unit δ) - ((1 - α₂) • unit h + α₂ • unit δ)
      = (α₁ - α₂) • (unit δ - unit h)
    module
  have hmn : ‖lipMix h δ α₁ - lipMix h δ α₂‖
      = |α₁ - α₂| * ‖unit δ - unit h‖ := by
    rw [hm12]
    by_cases hsign : 0 ≤ α₁ - α₂
    · rw [norm_smul_of_nonneg hsign, abs_of_nonneg hsign]
    · have hpos : 0 ≤ α₂ - α₁ := by linarith
      have he : α₁ - α₂ = -((α₂ - α₁)) := by ring
      rw [he, neg_smul, norm_neg, norm_smul_of_nonneg hpos,
        abs_neg, abs_of_nonneg hpos]
  have hu := norm_unit_sub (lipMix h δ α₁) (lipMix h δ α₂) hm₁ hm₂
  rw [hmn] at hu
  have hA : ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ
      ≤ 2 * (|α₁ - α₂| * ‖unit δ - unit h‖) := by
    have hmono : ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ
        ≤ ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * ‖lipMix h δ α₁‖ :=
      mul_le_mul_of_nonneg_left hμ (norm_nonneg _)
    linarith [hu, hmono]
  -- unit directions are 2-close
  have hv2 : ‖unit δ - unit h‖ ≤ 2 := by
    have h1 := norm_sub_le (unit δ) (unit h)
    have h2 : ‖unit δ‖ = 1 := norm_unit hδ
    have h3 : ‖unit h‖ ≤ 1 := by
      by_cases hh : h = 0
      · subst hh
        rw [unit_zero, norm_zero]
        norm_num
      · rw [norm_unit hh]
    linarith [h1, h2, h3]
  have hfinal : ‖h‖ * (‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ)
      ≤ 4 * ‖h‖ * |α₁ - α₂| := by
    have step1 : ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ
        ≤ 2 * |α₁ - α₂| * 2 := by
      have mono : 2 * |α₁ - α₂| * ‖unit δ - unit h‖
          ≤ 2 * |α₁ - α₂| * 2 :=
        mul_le_mul_of_nonneg_left hv2
          (mul_nonneg (by norm_num) (abs_nonneg (α₁ - α₂)))
      have eq1 : 2 * (|α₁ - α₂| * ‖unit δ - unit h‖)
          = 2 * |α₁ - α₂| * ‖unit δ - unit h‖ := by ring
      rw [eq1] at hA
      linarith [hA, mono]
    have mono2 : ‖h‖ * (‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ)
        ≤ ‖h‖ * (2 * |α₁ - α₂| * 2) :=
      mul_le_mul_of_nonneg_left step1 (norm_nonneg h)
    have eq2 : ‖h‖ * (2 * |α₁ - α₂| * 2) = 4 * ‖h‖ * |α₁ - α₂| := by ring
    linarith [mono2, eq2]
  rw [hn, show (‖h‖ * ‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖) * μ
      = ‖h‖ * (‖unit (lipMix h δ α₁) - unit (lipMix h δ α₂)‖ * μ) from by ring]
  exact hfinal

/-- Worked example in R: unit 3 = 1, unit (-4) = -1, the mixture at
alpha = 1/4 is 1/2, and the write returns 3 - the norm of h. -/
example : lipWrite (3 : ℝ) (-4 : ℝ) (1 / 4) = 3 := by
  norm_num [lipWrite, lipMix, unit, Real.norm_eq_abs]

end SzlVerifiedFrontier
