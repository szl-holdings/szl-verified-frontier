import SzlVerifiedFrontier.Sensitivity
import Mathlib.Tactic.NormNum

open SzlVerifiedFrontier

-- These names must be available to an ordinary downstream importer.
example (k d : ℝ) : ‖propagation k d‖ = 1 :=
  norm_propagation_eq_one k d

example (k d0 δ : ℝ) (hk : 0 ≤ k) :
    ‖propagation k (d0 + δ) - propagation k d0‖ ≤ k * |δ| :=
  propagation_sensitivity hk d0 δ

example (k d0 δ err : ℝ) (hk : 0 ≤ k) (hb : k * |δ| ≤ err) :
    ‖propagation k (d0 + δ) - propagation k d0‖ ≤ err :=
  propagation_within_tolerance k d0 δ err hk hb

-- The df/2 tolerance face composes with the sensitivity certificate:
-- a 0.1 thickness error at wavenumber k = 1 stays inside tolR 0.2.
example : ‖propagation 1 (0.5 + 0.1) - propagation 1 0.5‖ ≤ tolR 0.2 :=
  propagation_within_tolerance 1 0.5 0.1 (tolR 0.2) (by norm_num)
    (by norm_num [tolR])

-- Axiom audit: the certificates must not depend on sorryAx.
#print axioms SzlVerifiedFrontier.propagation_sensitivity
#print axioms SzlVerifiedFrontier.norm_propagation_eq_one
#print axioms SzlVerifiedFrontier.hasDerivAt_propagation
