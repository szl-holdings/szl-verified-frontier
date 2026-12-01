import SzlVerifiedFrontier.Mathlib
import Mathlib.Tactic.NormNum

open SzlVerifiedFrontier

-- These names must be available to an ordinary downstream importer.
example (r e : ℝ) (he : 0 ≤ e) : WithinAbsR r r e :=
  withinAbsR_self r e he

example {f nominal df err : ℝ} (hd : 0 ≤ df)
    (hm : WithinAbsR f nominal err) (he : err ≤ tolR df)
    (hb : inBandR nominal) : inBandTolR f df :=
  band_roundtripR hd hm he hb

-- Half-bin edges are closed. The next whole Hz on either side is outside.
example : inBandTolR (1375 / 2) 5 ∧ inBandTolR (4005 / 2) 5 := by
  norm_num [inBandTolR, bandLoR, bandHiR, tolR]

example : ¬inBandTolR 687 5 ∧ ¬inBandTolR 2003 5 := by
  norm_num [inBandTolR, bandLoR, bandHiR, tolR]
