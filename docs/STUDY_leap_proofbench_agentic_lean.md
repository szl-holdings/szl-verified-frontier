# Study: Agentic Lean Proving Leaders (LEAP, ProofBench) - Absorb Plan

Lap: leader-scrape 2026-12-02. Kimi ruling: LEADER-ABSORB-LEAP-CREUSOT-ACOUSTIPY
(nonce KIMI-LEADERSCRAPE-20261202-8c4f21, receipt content_sha256
364037c19c3b193f99c1f95252285b7e4ed4f8a96a4ef2f36098b662c2e68fba).
Propose-only doc. No device work; authored via GitHub API while the LPBench
full run holds the device (zero-CPU doctrine).

## Leaders scraped (attribution: results below belong to their authors)

### LEAP - agentic formal proving framework
Source: arXiv 2606.03303 (v3, 2026-11-12), Kung et al.
- General-purpose LLMs driven agenticly: informal blueprint -> Lean compiler
  interaction loop -> iterative self-refinement -> problem decomposition.
- Reported: 2025 Putnam 12/12 solved; on their new Lean-IMO-Bench one-shot
  formal solve rate for general LLMs raised from <10% to 70%, vs 48% for a
  specialized gold-medal-caliber IMO system.
- Introduces Lean-IMO-Bench: IMO-style problems, short statements, highly
  non-routine multi-step proofs, designed because older benchmarks saturate.

### ProofBench - workshop comparison harness
Source: github.com/Praneeth-Suresh/ProofBench
- Fixed-model comparison: baseline one-shot LLM vs agent variants on the same
  miniF2F tasks; identical task/model configuration across agents.
- Mock-model mode for fast local iteration without API credentials; optional
  Lean-verified runs; uv-based dependency setup.

## Absorbable patterns (what we take; we claim nothing of theirs)

1. Separate the metrics: blueprint validity, compiler-error recovery,
   decomposition quality, and final proof acceptance must be tracked as
   distinct signals, not a single solve rate.
2. Fixed-model baseline-vs-agent comparison: any estate agent eval must pin
   model, tokenizer, seeds, budgets and time caps, and compare against a
   one-shot baseline under identical conditions.
3. Mock-model CI: harness self-tests must run against a mock model on GitHub
   Actions, never on the device, so harness changes are provable during
   device-occupied periods.
4. Non-saturated eval reference: Lean-IMO-Bench is the current reference for
   "hard enough" formal evals; saturated benchmarks must not anchor claims.
5. Informal-blueprint loop: for the planned post-benchmark search-on agent
   configuration, the blueprint -> compiler -> refine loop is the leading
   architecture to study before implementation.

## Estate application (staged, zero device CPU now)

- Design-only now: a future eval harness for szl-verified-frontier targets
  (dot_f64, COFFEE oracles) should adopt patterns 1-4 from day one.
- All implementation is POST-BENCH or SALAD-ROUTE per the ruling; nothing in
  this PR executes code or consumes device CPU.
- Red line: no laundering. LEAP/ProofBench numbers stay attributed; estate
  claims require our own receipts (wave-logs) and local/CI evidence.
