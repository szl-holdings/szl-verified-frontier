import SzlVerifiedFrontier.LipWrite
import Mathlib.Tactic.NormNum

open SzlVerifiedFrontier

variable {E : Type*} [NormedAddCommGroup E] [NormedSpace ℝ E]

-- These names must be available to an ordinary downstream importer.
example (h δ : E) : lipWrite h δ 0 = h :=
  lipWrite_zero h δ

example (h δ : E) (hδ : δ ≠ 0) : lipWrite h δ 1 = ‖h‖ • unit δ :=
  lipWrite_one hδ h

example (δ : E) (α : ℝ) : lipWrite 0 δ α = 0 :=
  lipWrite_h_zero δ α

example (h : E) (hh : h ≠ 0) (α : ℝ) (hα : α < 1) : lipWrite h 0 α = h :=
  lipWrite_delta_zero hh hα

example (h δ : E) (α : ℝ) (hm : lipMix h δ α ≠ 0) :
    ‖lipWrite h δ α‖ = ‖h‖ :=
  norm_lipWrite_eq hm

example (x : E) (hx : x ≠ 0) : ‖unit x‖ = 1 :=
  norm_unit hx

-- Worked numeric face in R: the write at alpha = 1/4 returns the norm.
example : lipWrite (3 : ℝ) (-4 : ℝ) (1 / 4) = 3 := by
  norm_num [lipWrite, lipMix, unit, Real.norm_eq_abs]

-- Axiom audit: the certificates must not depend on sorryAx.
#print axioms SzlVerifiedFrontier.lipWrite_sens_delta
#print axioms SzlVerifiedFrontier.lipWrite_sens_alpha
#print axioms SzlVerifiedFrontier.norm_lipWrite_eq
#print axioms SzlVerifiedFrontier.lipWrite_zero
#print axioms SzlVerifiedFrontier.norm_unit_sub
