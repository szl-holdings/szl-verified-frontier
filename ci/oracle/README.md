# ci/oracle - A8 post-bench drivers re-homed to GitHub Actions (PROPOSE-ONLY)

Ledger row 2006, item A8. Not to be merged without Stephen's yes.

| Device-staged driver (C:\SZL\postbench, read-only source) | Re-homed here |
|---|---|
| `02_numpy_oracle.py` (numpy==2.2.6 pin; staged body was a stub) | `numpy_oracle.py`: independent vectorized NumPy transfer-matrix oracle for `coffee_tmm_1d`, compared with `coffee/solver.py` at abs 1e-12 |
| `03_coffee_examples.py` (staged body was a stub) | `coffee_examples.py`: certifies every `examples/*.coffee`, validates with the independent checker, replays the frozen pass03 malformed corpus fail-closed |
| `01_creusot_dot_f64.py` | Out of scope (A8 names only 02 and 03); already covered by `creusot-dotf64-poc.yml` |

Differences from the device drivers, stated plainly:

- The device gates (LPBench heartbeat `sha256sums=true`, `spec_extension_landed.json`) are laptop-local files and do not apply on a runner. The workflow is manual (`workflow_dispatch`) plus a pull_request run limited to `ci/oracle/**` and the workflow file; the weekly schedule is wired but disabled unless repo variable `A8_ORACLE_SCHEDULE_ENABLED=true`.
- The staged stages `coffee_tmm_oblique`, `coffee_multiband`, `coffee_jca_porous` need spec-extension code that is not in this repo. They are recorded `NOT_RUN` in the receipt; no claim is made for them. No new examples are authored (spec-extension-before-examples guard stays).
- Results are evidence under the stated model assumptions, not physical truth.

Workflow: `.github/workflows/a8-oracle.yml` (pinned action SHAs, `contents: read`, no secrets, artifacts: `coffee-examples-receipts`, `numpy-oracle-receipt`).
