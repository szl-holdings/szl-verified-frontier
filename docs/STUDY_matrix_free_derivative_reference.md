# Matrix-free derivative reference (propose-only)

This extends the existing certified-differentiation research lane, not the trusted theorem base or the production kernel. A fixed synthetic polynomial on three rational inputs has vector output F=(x²+xy, yz²+x) and scalar loss f=F₁²+F₂². The original 12-node computational DAG has only add/multiply nodes. A forward tangent sweep computes Jv; a reverse adjoint and differentiated adjoint sweep compute Jᵀw, ∇f and Hf v, without materializing J or H on that path. A separately written dense analytic oracle checks all these operations on four fixed points/directions, including exact fractions, zero and negative inputs. It checks adjoint consistency, Hessian symmetry pairing, zero direction, bad dimensions and deliberately wrong results. Python executes exact rational arithmetic here; this is an empirical fixture comparison, not a Lean proof, general AD compiler, hardware benchmark, physical model, or release.

Run: `python -B tests/test_polynomial_derivative_reference.py`, then `python -B -O tests/test_polynomial_derivative_reference.py`. Four test cases per mode, 32 assertions/expected exception controls per mode, including 4 point subtests. Both ran via Desktop Commander on Dec 31, 2026.

## Research lineage

- [Baydin, Pearlmutter, Radul, Siskind: AD survey](https://jmlr.org/papers/v18/17-468.html): forward/reverse mode distinction.
- [Pearlmutter: Fast Exact Multiplication by the Hessian](https://doi.org/10.1162/neco.1994.6.1.147): directional differentiation of a gradient computation.
- [JAX JVP/VJP](https://docs.jax.dev/en/latest/jacobian-vector-products.html) and [PyTorch function transforms](https://docs.pytorch.org/tutorials/intermediate/jacobians_hessians.html): matrix-free products and framework baselines.
- [Enzyme](https://github.com/EnzymeAD/Enzyme): compiler-level derivatives; do not introduce a compiler dependency into this rung.
- [Ramy Shahin, Automatic Certified Differentiation in Lean](https://arxiv.org/abs/2610.36396): certificate composition and explicit domains, already studied in `STUDY_certified_differentiation.md`. [Mathlib](https://github.com/leanprover-community/mathlib4) provides derivative predicates; no new theorem is asserted by this fixture.

## Proposed ownership and future integration

- Willay: a proposed typed derivative request, explicit shape, domain, smoothness assumption, direction and cotangent bindings, exact source/input/output IDs; static declarations cannot certify correctness.
- Quartet: Python reference orchestration; Rust numerical kernels only after separate qualification and measured tolerances; Lean prove the restricted composition rules and refinement; COFFEE carries mathematical material domain and units when applicable, never infer units from a derivative number. Khipu receipt chain binds input, source, derivative direction, toolchain, observed verdict and oracle/proof identity separately.
- DAG/RAG/HiRAG: a numeric computational DAG is not a retrieval/provenance DAG. Discrete edge choices, top-k membership, citations, rights and evidence admission must not be differentiated as if smooth; use derivatives only for explicitly differentiable continuous scoring components with frozen candidates and independent evaluation. Keep provenance and authorization hard gates.
- Future actual framework comparison needs exact versions, dtype/backend, finite-difference tolerance study, nondifferentiability/unsupported-op controls, independent proof replay and measured runtime/memory. Never materialize a billion-parameter dense Hessian (4×10¹⁸ bytes at FP32). No real model training, data, HF publication or runtime effects.
