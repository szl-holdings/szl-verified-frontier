# ci/oracle - A8 post-bench drivers re-homed to GitHub Actions (PROPOSE-ONLY)

Ledger row 2006, item A8. Not to be merged without Stephen's yes.

| Device-staged driver (C:\SZL\postbench, read-only source) | Re-homed here |
|---|---|
| `02_numpy_oracle.py` (numpy==2.2.6 pin; staged body was a stub) | `numpy_oracle.py`: vectorized NumPy transfer-matrix *implementation* of the documented `coffee_tmm_1d` model, compared with `coffee/solver.py` at abs 1e-12. This is not independent physics validation. |
| `03_coffee_examples.py` (staged body was a stub) | `coffee_examples.py`: certifies every `examples/*.coffee` (positive programs only), validates with the independent checker, replays the frozen pass03 malformed corpus fail-closed |
| `01_creusot_dot_f64.py` | Out of scope (A8 names only 02 and 03); already covered by `creusot-dotf64-poc.yml` |

Corpus contract: `examples/*.coffee` must certify. Legitimate negatives live only in `audit/d/pass03-corpus` and must be rejected (exit 2, `CERTIFY_FAILED` prefix, no receipt, case bytes unchanged before and after the CLI). The CLI writes that prefix first on failure; the driver also runs the child with `PYTHONWARNINGS=ignore`.

Differences from the device drivers, stated plainly:

- The device gates (LPBench heartbeat `sha256sums=true`, `spec_extension_landed.json`) are laptop-local files and do not apply on a runner. The workflow is manual (`workflow_dispatch`) plus a pull_request run when `ci/oracle/**`, the workflow file, `coffee/**`, `examples/**`, or `audit/d/pass03-corpus/**` change; the weekly schedule is wired but disabled unless repo variable `A8_ORACLE_SCHEDULE_ENABLED=true`.
- The staged stages `coffee_tmm_oblique`, `coffee_multiband`, `coffee_jca_porous` need spec-extension code that is not in this repo. They are recorded `NOT_RUN` in the receipt; no claim is made for them. No new examples are authored (spec-extension-before-examples guard stays).
- Results are evidence under the stated model assumptions, not physical truth.
- NumPy is installed with `pip install --require-hashes --no-cache-dir` from `requirements-oracle.txt` (numpy==2.2.6, hashes from PyPI). The run is not otherwise hermetic: the GitHub-hosted image and pip index are still in the trust set.
- The frequency grid uses the same formula as `coffee.solver.solve_band`: `f_i = f_min + i * (f_max-f_min)/(points-1)`. Receipts record runtime (`sys.version`, platform, NumPy version) and frequency-grid diagnostics.

Workflow: `.github/workflows/a8-oracle.yml` (pinned action SHAs, `contents: read`, no secrets, `ubuntu-24.04`, artifacts: `coffee-examples-receipts`, `numpy-oracle-receipt`).
