#!/usr/bin/env python3
"""Run the full Phase 1 test suite: python selfcheck + COFFEE tests.

Exit nonzero on any failure. Green here means the reference slice is
internally consistent and deterministic; nothing is certified physics.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    steps = [
        ("python selfcheck", [sys.executable, os.path.join(ROOT, "python", "selfcheck.py")]),
        ("coffee test suite", [sys.executable, "-m", "unittest", "discover", "-s",
                                os.path.join(ROOT, "tests"), "-v"]),
    ]
    for name, cmd in steps:
        print("== " + name + " ==")
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode != 0:
            print("FAILED at: " + name)
            return r.returncode
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
