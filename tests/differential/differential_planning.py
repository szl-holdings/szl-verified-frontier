"""Compare exact path enumeration with Lean's bounded C3 recurrence.

Run from the repository root with Python 3 and the pinned Lean toolchain:
    python -S tests/differential/differential_planning.py
"""

from fractions import Fraction
from itertools import product
from pathlib import Path
import subprocess


LEAN = Path(__file__).resolve().parents[2] / "lean"
MODEL = """import SzlVerifiedFrontier.Planning
open SzlVerifiedFrontier.Planning

def walk : System Bool Bool Bool where
  policy i _ x := if i then !x else x
  step _ x a b := if b then a else x
  stage n x a := (n : Rat) + (if x then 2 else 0) + (if a then 1 else 0)
  terminal x := if x then 5 else 0

"""


def expected(horizon, start, invert):
    """Sum whole trajectories with equal mass, without a Bellman recursion."""
    total = 0
    for draws in product((False, True), repeat=horizon):
        state = start
        for elapsed, switch in enumerate(draws):
            action = state ^ invert
            total += horizon - elapsed - 1 + 2 * state + action
            if switch:
                state = action
        total += 5 * state
    return Fraction(total, 2**horizon)


def main():
    checks = []
    for n, x, i in product(range(5), (False, True), (False, True)):
        cost = expected(n, x, i)
        checks.append(
            f"example : value walk {str(i).lower()} {n} {str(x).lower()} "
            f"= {cost.numerator} / {cost.denominator} := by decide +kernel"
        )
    subprocess.run(["lake", "build", "SzlVerifiedFrontier.Planning"], cwd=LEAN, check=True)
    subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=LEAN,
        input=MODEL + "\n".join(checks) + "\n",
        text=True,
        check=True,
    )
    print(f"Lean checked {len(checks)} exact Python path expectations for horizons 0-4.")


if __name__ == "__main__":
    main()
