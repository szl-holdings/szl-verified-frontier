# Receipt digests are not RFC 8785, and the fix is additive

- Date: 2026-12-23
- Seat: CTO, LAP267
- Target: `szl-holdings/szl-verified-frontier`, protected `main` at `87c13b2a3698e63fa015a06824c7e6864ca0989d`
- Status: finding VERIFIED by execution; fix proposed, not merged

## How this was measured

`main` was read through the GitHub API, pinned to that commit, and every file
below was fetched at that SHA with its git blob SHA captured. Nothing here is
recalled, inferred from a name, or taken from a local clone that might be stale.
The commit is one ahead of the previously recorded `0e239cc7`, which is the
drift a recorded SHA cannot catch by construction.

## The finding

`python/szl_verified_frontier/emit_receipt.py` hashes receipts with

```python
canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
```

That is deterministic Python, but it is not RFC 8785 (JCS). For the same receipt
object, this function and a conforming implementation compute different digests
in the five demonstrated cases below. ASCII strings and integers are a matching
negative control, not a divergence:

| case | value | legacy output | RFC 8785 output |
| --- | --- | --- | --- |
| integral float | `{"score": 1.0}` | `{"score":1.0}` | `{"score":1}` |
| non-ASCII string | `["café"]` | `"caf\u00e9"` | `"café"` |
| exponent | `{"abs": 1e-9}` | `1e-09` | `1e-9` |
| exponent | `{"abs": 1e-7}` | `1e-07` | `1e-7` |
| negative zero | `{"delta": -0.0}` | `-0.0` | `0` |
| non-ASCII key | `{"é": 1, "z": 2}` | escaped | UTF-8 literal |

Key *ordering* already agrees, because Python sorts by code point and RFC 8785
sorts by UTF-16 code unit, which coincide for this input. The divergence is
escaping and number form, not order.

A concrete receipt carries both digests:

```
receipt  result {"score": 1.0, "delta": -0.0}, tolerances {"abs": 1e-9}, assumptions ["café"]
legacy   3ef3397fe01d157e56f12b77ef637c758bab8c3d77f846a04d2881a62160a6a2
jcs      86c980b7f27f28acc048b417f1ff18dd7969f3db594b241b4d4729ac18be011e
```

## Why it matters here specifically

The quartet's second and third legs are Rust and Lean. Their whole purpose is to
recompute a claim independently. If the Python leg hashes receipts with a
Python-only serialiser, then a Rust verifier that implements JCS correctly will
report every receipt as tampered, and the natural response to that alarm is to
loosen the verifier. That is the failure mode this repository exists to prevent.
A divergence that only ever shows up as a false tamper alarm is more dangerous
than one that silently passes, because it trains reviewers to distrust the gate.

The chained structure compounds it. Receipts link by `prior_receipt`. A writer
that can change serialisation can recompute a digest and rewrite the links after
it, and the chain stays internally consistent. A verifier that only checks "does
each link hash to the next" sees a valid chain and cannot tell that a receipt's
semantics changed.

## A correction to the audit instrument itself

The audit tool that produced this finding was wrong first, and in the same
direction. Its RFC 8785 writer used Python `repr()`, which emits `1e-09` instead
of `1e-9`, and `1e+20` instead of the 21-digit integer form. That was fixed,
and the corrected behaviour is pinned by vectors for `1e-9`, `1e-7`, `1e-6`,
`1e20`, `1e21`, `-0.0`, `5e-324`, and `1.7976931348623157e308`. Numbers reported
above were taken only after that fix.

Recording this matters: a first pass that claimed "independent JCS" while
inheriting `repr()` would have been a false accusation aimed at the emitter.

## What this change does

Additive only:

1. `python/szl_verified_frontier/canonical_jcs.py` vendors a correct RFC 8785
   writer in the standard library alone.
2. `emit_receipt.receipt_sha256_jcs` exposes it.
3. `scripts/test_receipt_canonicalisation.py` proves both directions: the new
   function matches RFC 8785 vectors, and the legacy function still produces the
   digest it always produced.

What does **not** change: `receipt_sha256`, the schema, and the meaning of every
existing `prior_receipt` link. Receipts already written stay verifiable under
the legacy function. Migrating the historical chain is a separate decision with
an owner, because rewriting past digests breaks any external reference to them.

Verify with:

```
python -S scripts/test_receipt_canonicalisation.py
```

## Correction to the proposed divergence record

The original companion JSON labeled `C1_ascii_int_only` as `DIVERGES` with two
unequal hashes. That was false: ASCII/integer-only JSON has identical legacy
and JCS serialisation. The proposed record now supplies a literal receipt, pins
its shared digest `c987904fa2270f7cdd8220ae8f1520e4053cc418b7c05086f5eaf5a285c9337d`,
and marks it `MATCHES`. The erroneous original pair is retained only as an
explicitly superseded proposed-record correction. The executable JCS suite
asserts equality and reconciles the JSON control with its receipt and computed
digests. No immutable external receipt was rewritten.

The companion JSON's other build/test and advisory claims remain a historical
snapshot at its pinned base. Its explicit `snapshot_scope` now distinguishes
that snapshot from the later integrated-candidate execution recorded here.

## Review pass

An advisory review was run on the local Ollama runtime, model
`kimi-k3.1-pro:cloud`, and the answer echoed the nonce
`SZL-KIMI-LAP267-20261223080706` with `done_reason=stop`. It agreed that all six
cases are non-conformances, and identified negative zero as the most dangerous
for a chained log, for the reason above. It also concluded, correctly, that the
minimal fix is to vendor a JCS writer rather than post-process `json.dumps`, and
that existing receipts must stay on the legacy algorithm.

That is advice, not evidence. The evidence above is executable and reproducible
without any model.

## Still HOLD

Recorded, not resolved, by this document:

- The HF binding holds on an unexecuted replay; `docs/quartet-hf-binding.json`
  at this commit reports G1 to G5 PASS and holds for replay only.
- No signed quartet receipt with a verified PASS exists.
- Rust/Lean JCS parity remains unexecuted: neither leg currently implements
  `receipt_sha256_jcs`. The Python vectors do not prove cross-language agreement.
- Local execution on the integrated candidate passed the full Python suite
  (152 tests), the Python JCS vectors, and `lake build` with Lean 4.35.0.
  The initial `cargo test --locked` failed because `rust/Cargo.lock` was absent;
  after generating the dependency-free lockfile, `cargo test --locked` passed
  36 Rust unit tests plus binary/doc-test targets. CI and the differential
  harnesses now use `--locked` to enforce the same graph.
- Raw-hashed cache fixtures and canonical state-inventory JSON now have explicit
  LF checkout rules. Existing CRLF working copies initially failed seven raw
  fixture digests and one canonical-byte inventory test. The committed LF blobs
  reproduce every recorded digest without changing fixture values or hashes.
  The full suite passes after restoring those bytes from Git.
- These establish local build and contract execution, not a signed release
  receipt or a cross-language JCS proof.
