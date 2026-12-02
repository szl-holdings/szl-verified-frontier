"""Minimal block-KV cache (rung C PR#3): szl.blockkv.canonical/v1 implementation.

Implements the canonical form PINNED by audit/c/rung2-spec.md and the golden
vectors in audit/c/cache-differential/rung2-golden.json. This module is the
production realization the PR#2 test-scope reference pinned: it must reproduce
every golden vector bit-exactly (raw_sha256 / canonical_sha256 / canonical_hex).

Discipline (audit/c/state-invariants.json, audit/c/blockkv.schema.json):
- KV-004 / INV-006: cache keys are the canonical digest over the CLOSED field
  set (contract, kernel_version, fp_mode, platform, payload_sha256,
  grounding_receipts) with the volatile created_at EXCLUDED. Raw receipt
  hashes are FORBIDDEN as cache keys.
- KV-005: fail-closed. A rejected entry is never stored; no partial state.
- KV-008: cache-on vs cache-off public results must be bit-identical.
  Cache is OFF by default. The differential tests in
  tests/test_c_rung3_cache.py witness the bit-identity.
- Uniqueness is (canonical_digest, entry_id): the digest alone is NOT
  uniqueness (audit/c/rung2-spec.md).
- Storage path/filename NEVER contributes to identity (path independence);
  record identity is re-verified from record CONTENT on every load.
- Interrupted-write safety: records land via temp-file + atomic replace, so
  a crash leaves either the complete old record or the complete new one;
  stranded .tmp files are never served, and a truncated/corrupt record is
  refused fail-closed, never partially served.
- Corrupt-record reload policy (explicit): one corrupt record fails the
  ENTIRE restart reload closed, never served, leaving no partial index;
  direct per-record lookups stay per-record fail-closed.
- put() is persistence-first: a failed write leaves no memory state.
- Memo keys are type-gated and verdicts memoize only after complete
  validation passes: a mixed-type twin can neither derive nor inherit
  a memoized verdict.
- No performance claim is made anywhere: this is the MINIMAL correctness-
  first cache the stack strategy requires, not an optimization.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

__all__ = [
    "BlockKVCache",
    "BlockKVError",
    "canonical_entry_bytes",
    "canonical_digest",
    "validate_entry",
    "SCHEMA",
    "CANONICAL_TAG",
    "CANONICAL_FIELDS",
    "REQUIRED_FIELDS",
]

SCHEMA = "szl.blockkv.state/v1"
CANONICAL_TAG = b"szl.blockkv.v1|"
CANONICAL_FIELDS = ("contract", "kernel_version", "fp_mode", "platform",
                    "payload_sha256")
REQUIRED_FIELDS = ("artifact_sha256", "contract", "kernel_version", "fp_mode",
                   "platform", "payload_sha256", "grounding_receipts",
                   "created_at")
_HEX = set("0123456789abcdef")
RECORD_SUFFIX = ".blockkv.json"


class BlockKVError(ValueError):
    """Fail-closed rejection (KV-005). Never raised for a stored entry."""


def _length_prefixed(raw: bytes) -> bytes:
    if len(raw) >= 1 << 32:
        raise BlockKVError("field too long for the v1 length prefix")
    return len(raw).to_bytes(4, "big") + raw


def canonical_entry_bytes(entry: dict) -> bytes:
    """szl.blockkv.canonical/v1: domain tag, fixed-order length-prefixed
    scalar fields, sorted grounding receipts, volatile fields excluded.
    Key coverage is CLOSED: unrecognised top-level fields never contribute.
    """
    if not isinstance(entry, dict):
        raise BlockKVError("entry must be an object")
    for f in CANONICAL_FIELDS + ("grounding_receipts",):
        if f not in entry:
            raise BlockKVError(f"missing canonical field {f!r}")
    out = bytearray(CANONICAL_TAG)
    for name in CANONICAL_FIELDS:
        out += _length_prefixed(str(entry[name]).encode("utf-8"))
    receipts = sorted(str(r) for r in entry["grounding_receipts"])
    out += len(receipts).to_bytes(4, "big")
    for r in receipts:
        out += _length_prefixed(r.encode("utf-8"))
    return bytes(out)


def canonical_digest(entry: dict) -> str:
    return hashlib.sha256(canonical_entry_bytes(entry)).hexdigest()

def _type_gate(entry: dict) -> bool:
    """True only when every canonical field and every grounding receipt is
    a non-empty str, so a mixed-type twin cannot derive a memo lookup key
    (adjudication amendment 2: memos keyed by the typed representation)."""
    for f in CANONICAL_FIELDS:
        if not isinstance(entry.get(f), str) or not entry[f]:
            return False
    gr = entry.get("grounding_receipts")
    if not isinstance(gr, list) or not gr:
        return False
    return all(isinstance(r, str) and r for r in gr)


def validate_entry(entry: object) -> str:
    """Fail-closed entry validation. Returns the canonical digest on success,
    raises BlockKVError on any malformation or duplicate-ID collision
    (recorded artifact_sha256 != recomputed canonical digest). Pure: this
    writes nothing (KV-005).
    """
    if not isinstance(entry, dict):
        raise BlockKVError("entry must be an object")
    if not entry:
        raise BlockKVError("entry is empty")
    schema = entry.get("schema", SCHEMA)
    if schema != SCHEMA:
        raise BlockKVError(f"unsupported schema {schema!r}")
    missing = [f for f in REQUIRED_FIELDS if f not in entry]
    if missing:
        raise BlockKVError(f"missing required fields {missing}")
    for f in ("artifact_sha256", "payload_sha256"):
        v = entry[f]
        if not isinstance(v, str) or len(v) != 64 or any(c not in _HEX for c in v):
            raise BlockKVError(f"{f} must be a 64-char lowercase hex string")
    for f in ("contract", "kernel_version", "fp_mode", "platform", "created_at"):
        if not isinstance(entry[f], str) or not entry[f]:
            raise BlockKVError(f"{f} must be a non-empty string")
    gr = entry["grounding_receipts"]
    if (not isinstance(gr, list) or not gr
            or any(not isinstance(r, str) or not r for r in gr)):
        raise BlockKVError("grounding_receipts must be a non-empty list of non-empty strings")
    digest = canonical_digest(entry)
    if entry["artifact_sha256"] != digest:
        raise BlockKVError(
            "duplicate-id/collision: recorded artifact_sha256 does not equal "
            "the recomputed canonical digest")
    return digest


class BlockKVCache:
    """Minimal (digest, entry_id)-keyed block-KV cache. Cache-OFF by default.

    The memoized validation surface validate() must be bit-identical with the
    cache off and on (KV-008); a hit is only served when the non-canonical
    required fields (schema, created_at, artifact_sha256 claim) and every
    canonical field type also check out, so an adversarial near-miss entry
    can never inherit a memoized verdict it did not earn. Memo keys are
    type-gated and verdicts memoize only after complete validation passes
    (adjudication amendment 2).
    """

    def __init__(self, enabled: bool = False, store_dir=None):
        if not isinstance(enabled, bool):
            raise BlockKVError("enabled must be bool")
        self.enabled = enabled
        self.store_dir = Path(store_dir) if store_dir is not None else None
        self._entries = {}   # (digest, entry_id) -> entry
        self._ids = {}       # entry_id -> digest (uniqueness is the pair)
        self._results = {}   # digest -> True (memoized full-validation verdict)
        if self.store_dir is not None:
            self.store_dir.mkdir(parents=True, exist_ok=True)

    # -- identity helpers (path/filename NEVER part of identity) ----------

    def _record_path(self, digest: str, entry_id: str) -> Path:
        return self.store_dir / f"{digest}.{entry_id}{RECORD_SUFFIX}"

    def _persist(self, digest: str, entry_id: str, entry: dict) -> None:
        if self.store_dir is None:
            return
        payload = {"schema": SCHEMA, "canonical_sha256": digest,
                   "entry_id": entry_id, "entry": entry}
        data = json.dumps(payload, sort_keys=True, indent=2) + "\n"
        fd, tmp = tempfile.mkstemp(dir=str(self.store_dir), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._record_path(digest, entry_id))
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _load_record(self, path: Path) -> tuple:
        """Fail-closed record load: identity is re-derived from record
        CONTENT (path independence); a corrupt/truncated record is refused,
        never partially served (KV-005 / interrupted-write recovery)."""
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise BlockKVError(f"corrupt record {path.name}: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
            raise BlockKVError(f"record {path.name} is not a {SCHEMA} record")
        digest = payload.get("canonical_sha256")
        entry_id = payload.get("entry_id")
        if not isinstance(digest, str) or not isinstance(entry_id, str) or not entry_id:
            raise BlockKVError(f"record {path.name} lacks content identity")
        entry = payload.get("entry")
        recomputed = validate_entry(entry)  # raises on corrupt/partial entry
        if recomputed != digest:
            raise BlockKVError(
                f"record {path.name} content digest {recomputed} != recorded {digest}")
        return digest, entry_id, entry

    # -- public surface ----------------------------------------------------

    def put(self, entry: object, entry_id: str) -> str:
        """Fail-closed store. Returns the canonical digest. Rejects duplicate
        entry_id bound to a different digest (duplicate-ID collision).
        Persistence-first: a failed write leaves no memory state."""
        if not isinstance(entry_id, str) or not entry_id:
            raise BlockKVError("entry_id must be a non-empty string")
        digest = validate_entry(entry)  # KV-005: rejected entries never stored
        prev = self._ids.get(entry_id)
        if prev is not None and prev != digest:
            raise BlockKVError(
                f"duplicate-id collision: entry_id {entry_id!r} is already "
                f"bound to digest {prev}, refusing digest {digest}")
        # Persistence-first (adjudication amendment 1): the record is fully
        # persisted BEFORE any memory index is touched, so a failed write
        # leaves NO memory state (fault-injection tested); no rollback is
        # needed because nothing was mutated.
        self._persist(digest, entry_id, entry)
        self._entries[(digest, entry_id)] = entry
        self._ids[entry_id] = digest
        return digest

    def get(self, digest: str, entry_id: str):
        """Exact record lookup by (digest, entry_id); None when absent."""
        key = (digest, entry_id)
        if key in self._entries:
            return self._entries[key]
        if self.store_dir is None:
            return None
        path = self._record_path(digest, entry_id)
        if not path.exists():
            return None
        d, eid, entry = self._load_record(path)
        if d != digest or eid != entry_id:
            raise BlockKVError("record identity mismatch on load (fail-closed)")
        prev = self._ids.get(entry_id)
        if prev is not None and prev != d:
            raise BlockKVError(
                f"get(): entry_id {entry_id!r} is already bound to digest "
                f"{prev}, refusing {d} (fail-closed)")
        self._entries[key] = entry
        self._ids[entry_id] = d
        return entry

    def records_for_digest(self, digest: str) -> list:
        """All records sharing a canonical digest. The digest alone is NOT
        uniqueness: distinct entry_ids may legitimately share one digest."""
        return sorted(eid for (d, eid) in self._entries if d == digest)

    def load(self) -> "BlockKVCache":
        """Read-after-restart: rebuild the memory index from persisted
        records. Stranded .tmp files are ignored (never served); every
        record is re-validated fail-closed from content.

        Corrupt-record policy (adjudication amendment 3, explicit): a
        corrupt/truncated record fails the ENTIRE reload closed and is
        never served; the index rebuild is all-or-nothing (two-phase, so
        a failed reload leaves NO partial memory state, KV-005). Direct
        per-record get() lookups remain per-record fail-closed: an intact
        record is still served by exact-key lookup, the corrupt one
        refuses. Nothing beyond that is claimed."""
        if self.store_dir is None:
            return self
        entries, ids = {}, {}
        for path in sorted(self.store_dir.glob(f"*{RECORD_SUFFIX}")):
            digest, entry_id, entry = self._load_record(path)
            prev = ids.get(entry_id)
            if prev is not None and prev != digest:
                raise BlockKVError(
                    f"duplicate-id collision on restart: {entry_id!r} "
                    f"bound to {prev} and {digest}")
            entries[(digest, entry_id)] = entry
            ids[entry_id] = digest
        for entry_id, digest in ids.items():
            prev = self._ids.get(entry_id)
            if prev is not None and prev != digest:
                raise BlockKVError(
                    f"duplicate-id collision on restart: {entry_id!r} "
                    f"bound to {prev} and {digest}")
        self._entries.update(entries)
        self._ids.update(ids)
        return self

    def validate(self, entry: object) -> tuple:
        """Public validation surface. Returns (canonical_digest, cached).
        cache-OFF: full fail-closed validation on every call.
        cache-ON: a memoized verdict is served ONLY when the entry's
        non-canonical required fields and canonical field types also check
        out, so the public result is bit-identical either way (KV-008).
        """
        if not self.enabled:
            return validate_entry(entry), False
        # Amendment 2: the memo lookup key is derived ONLY from a
        # type-gated entry. canonical_entry_bytes() coerces scalars
        # (str(123) == "123"), so an int-typed twin shares a digest with
        # its str-typed twin; the gate means the twin can never even
        # DERIVE the lookup key, and the verdict is memoized only after
        # the complete validation guard passes below, so a non-string
        # entry can never populate _results.
        digest = None
        if isinstance(entry, dict) and _type_gate(entry):
            try:
                digest = canonical_digest(entry)
            except BlockKVError:
                digest = None
        if digest is not None and digest in self._results and self._hit_ok(entry, digest):
            return digest, True
        result = validate_entry(entry)
        self._results[result] = True
        return result, False

    @staticmethod
    def _hit_ok(entry: dict, digest: str) -> bool:
        """Cheap guard so a memoized verdict can only be inherited by an
        entry that would fully validate: adversarial near-misses (wrong
        schema, empty created_at, mismatched artifact_sha256 claim, non-str
        canonical fields) always fall through to full validation."""
        if entry.get("schema", SCHEMA) != SCHEMA:
            return False
        if not isinstance(entry.get("created_at"), str) or not entry["created_at"]:
            return False
        if entry.get("artifact_sha256") != digest:
            return False
        for f in CANONICAL_FIELDS:
            if not isinstance(entry.get(f), str) or not entry[f]:
                return False
        gr = entry.get("grounding_receipts")
        if not isinstance(gr, list) or not gr:
            return False
        return all(isinstance(r, str) and r for r in gr)
