# Extension: estate certified-puzzle evaluation harness (pure-stdlib, fail-closed)

A drop-in evaluation harness for scoring any model against the certified
unique-solution benchmark, built for the SZL governed-AI estate's frontier
lanes. Pure Python 3 standard library: no z3, no PySAT, no numpy — it runs
anywhere the estate runs (laptop, Salad container, CI).

## What it fixes and adds over the 2026-11-06 estate-4B extension

1. **Structured scoring instead of crude containment.** The 4B extension's
   README caveat ("a correct grid written in an unexpected format could score
   zero") is addressed head-on: strict scoring mirrors the paper's own
   `src/families` semantics (zebra value→house entries, n×n grid parsing,
   cell accuracy over non-given cells), and a tolerant extractor additionally
   recovers answers embedded in markdown fences, spaced/comma digit rows, and
   prose. Both scores are reported side by side; the headline metric stays
   strict, so nothing is inflated.
2. **Full verbatim outputs are preserved in the receipt.** The 2026-11-06
   extension stored only 300-character excerpts (its README says "full outputs
   are preserved verbatim", but the released file contains excerpts), which
   made independent re-scoring impossible. This harness writes every output
   byte-for-byte, so any score it reports can be re-adjudicated later.
3. **Fail-closed receipt protocol** (estate doctrine): schema
   `szl.certified-puzzle-eval/v2`, per-puzzle provenance, per-family×level
   aggregates for strict and tolerant metrics, DONE marker on success, ABORT
   marker + exit 3 on any error (no silent zeros).
4. **One puzzle per call** (the paper's protocol; batched calls changed accuracy
   more than level did), fixed-seed sampling, pinned max_tokens.

## Usage

```bash
# serve mode: query an OpenAI-compatible endpoint (vLLM etc.)
python3 certified_eval.py serve --benchmark=benchmark/puzzles.jsonl \
    --url=http://localhost:8080/v1/chat/completions --model=MODEL \
    --seed=3407 --levels=1,2,3 --per-family=3 --out=receipt.json

# score mode: re-score saved verbatim outputs (re-adjudication, offline)
python3 certified_eval.py score --benchmark=benchmark/puzzles.jsonl \
    --outputs=outputs.json --out=receipt.json

# self-test (16 stdlib unittests, no dependencies)
python3 certified_eval.py selftest
```

## Why the estate wants this

The benchmark is regenerable from a new seed, so evaluation items can be
certified fresh at eval time — never published before the eval, immune to
training-data contamination. That makes it the right adjudication substrate
for frontier decisions (adapter vs base, selector vs base) that the estate's
own fixed probe suites cannot guarantee. The receipt schema matches the
estate's fail-closed evidence chain (MEASURED labels, DONE/ABORT markers,
verbatim preservation) so results can enter the ledger directly.

## Receipt schema (`szl.certified-puzzle-eval/v2`)

```
{ "schema", "truth_label": "MEASURED_PRODUCTION_REASONING", "mode",
  "model", "seed", "n_puzzles",
  "aggregate": { strict/tolerant cell_acc and exact by family|level },
  "results": [ { "id", "family", "level", "answered", "output_verbatim",
                 "strict": {"cell_acc", "exact"},
                 "tolerant": {"cell_acc", "exact"}, "parse" } ],
  "status": "DONE" | "ABORT" }
```

## Tests

`python3 -m unittest test_certified_eval` — 16 tests: paper-semantics parity
(zebra and grid parsing), strict/tolerant scoring, given-cell exclusion,
placeholder cells getting no credit, markdown-wrapped answers, unparseable
output scoring zero without crashing, receipt round-trip, and verbatim
preservation. 16/16 green before this file was pushed (fail-closed gate).
