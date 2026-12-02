# Rung C PR#2 spec: cache differential harness + adversarial KATs + golden vectors

Status: PROPOSE-ONLY. No behavior change: this PR adds tests, fixtures and
docs only. No production store, no production cache, and no production
serializer is introduced (per the amended Kimi ruling recorded below).

## Scope (amended)

Per the stacked strategy (ruling DTX14-BLOCKKV-1200Z-7c2e91, confirmed
DTX15-CRUNG1-1620Z-b3f7a2), PR#2 is the differential harness and adversarial
KAT layer that will later adjudicate the PR#3 cache implementation. The
amended ruling for this PR: the reference substrate must be the EXISTING,
frozen, already-merged artifacts used unchanged; no new storage, hashing,
canonicalization or filesystem-serialization TCB; differential proof is
byte-level (raw vs canonical digests over committed fixtures plus the
existing state-inventory validator and receipt corpus); no caching semantics
are claimed until PR#3.

## Canonical form: szl.blockkv.canonical/v1 (definition, not implementation)

This is the normative definition the PR#3 implementation must reproduce
bit-exactly. It fills in the `cache_key.derivation` slot frozen by
`blockkv.schema.json` in PR#1 with a versioned binary form (JSON/JCS is
explicitly NOT the normative key form per the amended ruling):

- Domain-separation tag: the ASCII bytes `szl.blockkv.v1|`.
- Key coverage is CLOSED over exactly these entry payload fields, in this
  fixed order: `contract`, `kernel_version`, `fp_mode`, `platform`,
  `payload_sha256`, `grounding_receipts`. Unrecognised top-level fields
  (any caller-supplied id, any mutable metadata) are excluded and are never
  collision-resistant identity.
- Each scalar field: 4-byte big-endian byte length, then UTF-8 bytes.
- `grounding_receipts`: 4-byte big-endian count, then each receipt path
  length-prefixed the same way, entries sorted lexicographically.
- `created_at` is EXCLUDED (volatile, provenance only).
- `artifact_sha256` is EXCLUDED from the input because it is the DERIVED
  key: `artifact_sha256 = sha256(canonical_bytes)`.
- Key storage is digest PLUS a unique-entry-ID mapping; the digest alone is
  not uniqueness. Entry acceptance requires the recorded `artifact_sha256`
  to equal the recomputed canonical digest, which rejects duplicate-ID
  collisions (two entries claiming one key with different payloads).

Test-scope realization: `tests/test_c_rung2_differential.py` contains a
minimal reference realization of this form used ONLY to pin golden vectors
and to run the KATs. It is not production code; PR#3 must reproduce its
golden vectors bit-exactly (`rung2-golden.json`).

## KAT matrix (mandatory list per the amended ruling)

Realized in this PR (test module):

| KAT | Realization |
| --- | --- |
| volatile-only-diff key identity | volatile pair fixtures: identical canonical digest, different raw digests |
| payload-diff key divergence | payload pair fixtures: different canonical digests |
| raw-receipt-hash key rejection (INV-006) | measured: raw digests of the volatile pair differ while the canonical digest is identical |
| malformed / truncated / unsupported fail-closed, no partial write | malformed fixtures rejected with expected error classes; validation is pure; EVERY golden negative plus an inline unsupported-schema inventory executed through the validator CLI with --emit-receipt: nonzero exit, expected error printed, NO receipt file written |
| duplicate-ID collision rejection | duplicate_collision pair: equal claimed key with UNEQUAL recomputed canonical key, detected by recomputation (not stated fixture hashes); integrity recomputation rejects |
| green-predecessor chain-link resolution | landed receipt chain validated green by the unchanged `audit/tools/validate_receipts.py` |
| unknown-base refusal | existing state-inventory golden negatives (dangling basis, missing basis, bad sha) rejected by the unchanged validator |
| explicit key-coverage definition | this spec (closed field list; untrusted fields excluded) |
| invalid digest / length rejection | `malformed_bad_digest.json` (non-hex, wrong length) |
| empty / repeated / adversarial content | `adversarial_empty.json`, `adversarial_empty_receipts.json`; repeated content = payload pair identity case |
| cache-off / reference equivalence | data-level: pass07 determinism receipt (3 runs, one identical artifact sha) and pass05 frozen envelopes asserted from the landed receipts |
| actual persisted-byte comparison | golden vectors pin raw fixture bytes (sha256), canonical digests, AND the full committed canonical byte image (canonical_hex) compared byte-for-byte |
| independent expected public results | literal expected canonical digests pinned in TEST CODE (independent oracle, not self-derived from fixtures or the golden file) |
| base-commit pin verification (KV-007) | substrate blob pins resolve at BOTH HEAD and the frozen base commit d2c20df6 (never HEAD-only) |
| hardened PR#1 ancestor check | PR#1 commit must be an ancestor; shallow checkouts (e.g. CI) are deepened once so a merge-base result is PROOF; skip reserved for genuinely unavailable git or unprovable history; a present-but-not-ancestor commit with deep history FAILS |

Deferred to PR#3 (witness targets, NOT claimed here): read-after-restart and
interrupted-write recovery, path/file-name independence of the store,
cache-on vs cache-off bit-identity (KV-008), durability guarantees, any
performance or caching claim.

## Base and pinning discipline (KV-007)

- Frozen main at authoring: `d2c20df669f3e89a838cb2249aa85c159afc5aa7`.
- PR#1 commit `2af7690773c553c99a8cc6e3c950aafcc1660088` must be an ancestor
  of this branch (tested; not a moving-branch comparison).
- Frozen D base for all receipt facts: `26bf6eebc29e756b1d3e37268965f3a4a3635d2d`.
- Substrate pins are git BLOB identities (never smudged worktree bytes;
  blob-not-worktree doctrine), recorded in `rung2-manifest.json` and asserted
  by the test module at BOTH HEAD and the frozen base commit `d2c20df6`
  (pins must belong to the base, not merely to the branch tip).
- PR#1 ancestry is checked fail-closed: the skip path is reserved for
  genuinely unavailable git or unresolvable history; a present commit that
  is not an ancestor is a hard failure.

## Owner-gated (unchanged)

Merge authorization and base advancement; selection or change of the
canonical serialization or identifier design; PR#3 start; any caching,
migration, durability or performance claim; measurement thresholds or
benchmark claims; changes to protected files, CI or release scope; any
waiver of the mandatory KATs; KAT fixture sign-off.
