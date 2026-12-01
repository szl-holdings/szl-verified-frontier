# D-rung state-discovery inventory (pass 1)

Partial, pinned state-discovery inventory of the SZL estate per the rung-D
design ruling (Kimi advisory receipt `ac66ee46...`, 2026-12-01): what state
exists, where it lives, and which invariants it claims — grounded **only**
in extracted code facts, never in narrative.

## Layout

- `schema-v1.json` — normative reference for `szl-state-inventory/v1`
- `pass-01.inventory.json` — the inventory (canonical serialization; the
  validator enforces the exact canonical byte form)
- `pass-01.coverage.json` — what pass 1 covers and defers; counts pinned to
  the inventory by a test
- `validator/validate.py` — stdlib-only fail-closed validator
- `tests/test_validator.py` — unit tests + positive/negative goldens runner
- `golden/` — golden vectors (one positive, seven negative)

## Rules that matter

1. **Facts are atomic and cited.** Every fact carries
   `{repo, commit_sha, path, line_start, line_end, blob_sha}` from the pinned
   commit; the fact's commit must equal its repo's pinned commit.
2. **`c_eligible` is validator-derived, not author-asserted.** An invariant
   is eligible for rung C only when it is `status=fact`, its kind is a
   defined v1 kind (never `other`), its params conform to the kind's schema,
   and every basis id resolves to a fact. The validator recomputes the flag
   and rejects any disagreement, inference-to-C promotion, and free-text-only
   C invariants.
3. **Null means not-established.** A repo, path, or property absent here was
   not audited this pass — never "assumed absent from the estate". Blocking
   unknowns are recorded with `blocks_c: true`.
4. **Audited repos are read-only** in pass 1. The only writes in this rung
   land in this repo (szl-verified-frontier), on a unique branch, via PR.

## Running

```sh
python validator/validate.py --emit-receipt /tmp/receipt.json pass-01.inventory.json
python -m unittest discover -s tests -v
```

CI runs both on every change under `audit/d/state-inventory/` (workflow:
`.github/workflows/state-inventory.yml`). CI green means the inventory is
internally consistent — nothing more. It is not a completeness claim.
