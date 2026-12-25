import Std

/-!
A bounded C3 result for docs/WORLDMODEL_CONTRACT.md. Each step draws a fresh
fair bit. A shared index type enumerates admissible policies in each system.
Time is the number of steps left before the current action, minus one.
-/

namespace SzlVerifiedFrontier.Planning

structure System (S A I : Type) where
  policy : I → Nat → S → A
  step : Nat → S → A → Bool → S
  stage : Nat → S → A → Rat
  terminal : S → Rat

variable {S T A I : Type}

def value (m : System S A I) (i : I) : Nat → S → Rat
  | 0, x => m.terminal x
  | n + 1, x =>
    let a := m.policy i n x
    m.stage n x a +
      (value m i n (m.step n x a false) + value m i n (m.step n x a true)) / 2

/-- Coupling uses the same bit in both systems. The map only needs to
preserve the specified observables and dynamics on its image. -/
structure Transport (m : System S A I) (p : System T A I) (f : S → T) : Prop where
  policy : ∀ i n x, p.policy i n (f x) = m.policy i n x
  step : ∀ n x a b, p.step n (f x) a b = f (m.step n x a b)
  stage : ∀ n x a, p.stage n (f x) a = m.stage n x a
  terminal : ∀ x, p.terminal (f x) = m.terminal x

variable {m : System S A I} {p : System T A I} {f : S → T}

theorem value_transport (h : Transport m p f) (i : I) (n : Nat) (x : S) :
    value p i n (f x) = value m i n x := by
  induction n generalizing x with
  | zero => exact h.terminal x
  | succ n ih => simp only [value, h.policy, h.stage, h.step, ih]

/-- Require an actual minimizer. Empty or nonattaining classes have none. -/
def Minimum (m : System S A I) (n : Nat) (x : S) (v : Rat) : Prop :=
  (∃ i, value m i n x = v) ∧ ∀ j, v ≤ value m j n x

theorem minimum_transport (h : Transport m p f) (n : Nat) (x : S) (v : Rat) :
    Minimum p n (f x) v ↔ Minimum m n x v := by
  simp only [Minimum, value_transport h]

#print axioms value_transport
#print axioms minimum_transport

section Examples

private def coin : System Bool Bool Bool where
  policy i _ _ := i
  step _ _ a b := if a then b else false
  stage _ _ a := if a then 1 else 0
  terminal x := if x then 3 else 0

private def flipped : System Bool Bool Bool where
  policy i _ _ := i
  step _ _ a b := !(if a then b else false)
  stage _ _ a := if a then 1 else 0
  terminal x := if !x then 3 else 0

private theorem coupled : Transport coin flipped Bool.not := by
  constructor <;> intros <;> simp [coin, flipped]

example : value flipped true 2 true = value coin true 2 false :=
  value_transport coupled true 2 false

example : value coin true 2 false = 7 / 2 := by decide +kernel

example : Minimum flipped 2 true 0 := by
  apply (minimum_transport coupled 2 false 0).mpr
  constructor
  · exact ⟨false, by decide +kernel⟩
  · intro j
    cases j <;> decide +kernel

-- Keeping the original terminal cost breaks the coordinate change.
private def stale : System Bool Bool Bool := { flipped with terminal := coin.terminal }

example : value stale false 1 true ≠ value coin false 1 false := by decide +kernel

example : ¬ Transport coin stale Bool.not := by
  intro h
  have bad := h.terminal false
  exact (by decide : stale.terminal (!false) ≠ coin.terminal false) bad

end Examples
end SzlVerifiedFrontier.Planning
