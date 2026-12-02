"""Rung C PR#3: minimal block-KV cache differential + adversarial KATs.

Differential discipline (KV-008, audit/c/state-invariants.json): the
production module python/szl_verified_frontier/blockkv_cache.py must be
bit-identical with the cache OFF (default) and ON, across cold/warm/repeated/
reordered/interrupted scenarios and mutation tests, on every golden fixture
and every malformed fixture. This module witnesses that bit-identity and
realizes the KAT list the rung2 spec deferred to PR#3: read-after-restart,
interrupted-write recovery, path/filename independence, cache-on vs
cache-off bit-identity, duplicate-ID collision, and fail-closed no-partial-
state. No performance claim is tested or made.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "audit"
FIXTURES = AUDIT / "c" / "cache-differential" / "fixtures"
GOLDEN = AUDIT / "c" / "cache-differential" / "rung2-golden.json"

sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tests"))

from szl_verified_frontier import blockkv_cache as B          # production
import test_c_rung2_differential as R                          # pinned reference

VOL_PAIR = R.VOL_PAIR
PAYLOAD_PAIR = R.PAYLOAD_PAIR
DUP_PAIR = R.DUP_PAIR
MALFORMED = R.MALFORMED
VALID_FIXTURES = VOL_PAIR + PAYLOAD_PAIR + (DUP_PAIR[0],)


def load_fixture(name):
    return R.load_fixture(name)


def _outcome(cache, entry):
    """Bit-comparable public outcome of cache.validate: (kind, value)."""
    try:
        digest, cached = cache.validate(entry)
        return ("ok", digest, cached)
    except B.BlockKVError as exc:
        return ("err", type(exc).__name__, str(exc))


class TestGoldenBitExactness(unittest.TestCase):
    """PR#3 production canonical form must reproduce the PR#2 goldens."""

    def test_production_matches_golden_byte_images(self):
        g = json.loads(GOLDEN.read_text(encoding="utf-8"))
        for name, vec in g["vectors"].items():
            with self.subTest(vector=name):
                entry = load_fixture(name)
                actual = B.canonical_entry_bytes(entry)
                self.assertEqual(actual, bytes.fromhex(vec["canonical_hex"]))
                self.assertEqual(B.canonical_digest(entry), vec["canonical_sha256"])

    def test_production_equals_pinned_reference_on_all_fixtures(self):
        for path in sorted(FIXTURES.glob("*.json")):
            with self.subTest(fixture=path.name):
                entry = json.loads(path.read_text(encoding="utf-8"))
                try:
                    expected = R.canonical_entry_bytes(entry)
                except Exception:
                    continue  # malformed fixture: covered by fail-closed tests
                self.assertEqual(B.canonical_entry_bytes(entry), expected)

    def test_pinned_digest_oracle(self):
        pinned = {
            "volatile_pair_a.json": "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "volatile_pair_b.json": "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "payload_pair_a.json": "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "payload_pair_b.json": "777c99ccb0167138c70a2dbcbee8e58d8cdeadd0bd76f6319ca7e2adb0f3aad3",
            "duplicate_collision_a.json": "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "duplicate_collision_b.json": "777c99ccb0167138c70a2dbcbee8e58d8cdeadd0bd76f6319ca7e2adb0f3aad3",
        }
        for name, digest in sorted(pinned.items()):
            with self.subTest(fixture=name):
                self.assertEqual(B.canonical_digest(load_fixture(name)), digest)


class TestCacheOffDefault(unittest.TestCase):
    def test_cache_off_is_the_default(self):
        cache = B.BlockKVCache()
        self.assertFalse(cache.enabled, "KV-008 discipline: cache-off default")

    def test_cache_off_always_full_validation(self):
        cache = B.BlockKVCache()
        for name in VALID_FIXTURES:
            with self.subTest(fixture=name):
                d1, c1 = cache.validate(load_fixture(name))
                d2, c2 = cache.validate(load_fixture(name))
                self.assertEqual(d1, d2)
                self.assertFalse(c1)
                self.assertFalse(c2, "cache-off must never serve a memo verdict")


class TestKV008BitIdentity(unittest.TestCase):
    """KV-008 witness: public results bit-identical cache-off vs cache-on,
    across cold/warm/repeated/reordered scenarios and mutation tests."""

    def _both_caches(self):
        return B.BlockKVCache(enabled=False), B.BlockKVCache(enabled=True)

    def test_valid_fixtures_identical_cold_and_warm(self):
        # Cold/warm is a property of the KEY, not the fixture: fixtures that
        # share a canonical digest (the rung2 relations) legitimately HIT on
        # their first cache-on call, which is exactly the key discipline
        # (INV-006) working. The public RESULT must be bit-identical either
        # way, and the cached flag must follow the key, never the fixture.
        off, on = self._both_caches()
        seen_keys = set()
        for name in VALID_FIXTURES:
            with self.subTest(fixture=name):
                entry = load_fixture(name)
                digest = B.canonical_digest(entry)
                expected_cached = digest in seen_keys
                seen_keys.add(digest)
                cold_off = _outcome(off, entry)
                cold_on = _outcome(on, entry)
                warm_on = _outcome(on, entry)
                self.assertEqual(cold_off, ("ok", digest, False))
                self.assertEqual(cold_on, ("ok", digest, expected_cached),
                                 "cache-on result must match cache-off bit-exactly")
                self.assertEqual(warm_on, ("ok", digest, True),
                                 "repeat cache-on call must hit and stay identical")

    def test_malformed_fixtures_identical_rejections(self):
        off, on = self._both_caches()
        for name, expected in sorted(MALFORMED.items()):
            with self.subTest(fixture=name):
                entry = load_fixture(name)
                # prime the cache-on memo with every valid fixture first
                for v in VALID_FIXTURES:
                    on.validate(load_fixture(v))
                r_off = _outcome(off, entry)
                r_on = _outcome(on, entry)
                self.assertEqual(r_off[0], "err")
                self.assertEqual(r_off, r_on,
                                 "rejection must be bit-identical cache-on vs off")

    def test_reordered_sequences_identical(self):
        fixtures = list(VALID_FIXTURES) + list(MALFORMED)
        off, on = self._both_caches()
        for name in fixtures:
            self.assertEqual(_outcome(off, load_fixture(name))[0:2],
                             _outcome(on, load_fixture(name))[0:2])
        # replay in reverse order on a fresh cache-on instance
        on2 = B.BlockKVCache(enabled=True)
        for name in reversed(fixtures):
            with self.subTest(replay=name):
                self.assertEqual(_outcome(off, load_fixture(name))[0:2],
                                 _outcome(on2, load_fixture(name))[0:2])

    def test_mutation_near_miss_cannot_inherit_a_verdict(self):
        on = B.BlockKVCache(enabled=True)
        base = load_fixture(VOL_PAIR[0])
        digest, _ = on.validate(base)   # memoize the verdict
        mutations = [
            {"schema": "szl.blockkv.state/v2"},
            {"created_at": ""},
            {"artifact_sha256": "0" * 64},
            {"contract": 123},           # non-str canonical field
            {"grounding_receipts": []},
        ]
        for mut in mutations:
            with self.subTest(mutation=sorted(mut)):
                near = dict(base)
                near.update(mut)
                kind, *_ = _outcome(on, near)
                self.assertEqual(kind, "err",
                                 "a mutated near-miss must not inherit the memo verdict")
        # the untouched entry still hits
        self.assertTrue(on.validate(base)[1])

    def test_mixed_type_twin_cannot_derive_or_inherit_a_key(self):
        # Amendment 2 KAT: canonical_entry_bytes coerces scalars
        # (str(123) == "123"), so an int-typed canonical field shares the
        # digest with its str-typed twin. The twin must neither populate
        # the memo (full validation raises) nor derive/inherit the twin's
        # memoized key (type-gated lookup), and the rejection must be
        # bit-identical cache-on vs cache-off.
        off, on = self._both_caches()
        base = load_fixture(VOL_PAIR[0])
        twin_str = dict(base)
        twin_str["contract"] = "123"
        twin_str["grounding_receipts"] = sorted(set(list(base["grounding_receipts"]) + ["5"]))
        digest = B.canonical_digest(twin_str)
        twin_str["artifact_sha256"] = digest
        self.assertEqual(on.validate(twin_str), (digest, False))
        self.assertTrue(on.validate(twin_str)[1], "str-typed twin memoizes normally")
        twin_int = dict(twin_str)
        twin_int["contract"] = 123
        self.assertEqual(B.canonical_digest(twin_int), digest,
                         "the coercion asymmetry is real: digests collide")
        twin_rec = dict(twin_str)
        twin_rec["grounding_receipts"] = [5 if r == "5" else r for r in twin_str["grounding_receipts"]]
        self.assertEqual(B.canonical_digest(twin_rec), digest,
                         "receipt coercion collides the same way")
        self.assertEqual(_outcome(off, twin_int), _outcome(on, twin_int),
                         "mixed-type rejection bit-identical")
        self.assertEqual(_outcome(off, twin_rec), _outcome(on, twin_rec),
                         "mixed-receipt rejection bit-identical")

    def test_volatile_pair_shares_one_key(self):
        """INV-006: raw bytes differ (the trap), canonical key is identical,
        so the second volatile twin is a cache HIT (raw-hash keying would
        have missed it)."""
        on = B.BlockKVCache(enabled=True)
        a, b = (load_fixture(n) for n in VOL_PAIR)
        self.assertNotEqual((FIXTURES / VOL_PAIR[0]).read_bytes(),
                            (FIXTURES / VOL_PAIR[1]).read_bytes())
        first = on.validate(a)
        second = on.validate(b)
        self.assertEqual(first[0], second[0], "same canonical key")
        self.assertFalse(first[1])
        self.assertTrue(second[1], "volatile twin must hit the same cache key")


class TestStoreSemantics(unittest.TestCase):
    def _tmp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def test_put_get_roundtrip_and_duplicate_id_collision(self):
        cache = B.BlockKVCache(store_dir=self._tmp())
        a = load_fixture(DUP_PAIR[0])
        b = load_fixture(DUP_PAIR[1])   # same claimed key, different payload
        digest_a = cache.put(a, "entry-1")
        self.assertEqual(digest_a, a["artifact_sha256"])
        self.assertEqual(cache.get(digest_a, "entry-1"), a)
        with self.assertRaises(B.BlockKVError):
            cache.put(b, "entry-1")     # same entry_id, different digest
        self.assertIsNone(cache.get(B.canonical_digest(b), "entry-1"))

    def test_digest_alone_is_not_uniqueness(self):
        cache = B.BlockKVCache()
        entry = load_fixture(VOL_PAIR[0])
        d1 = cache.put(entry, "id-alpha")
        d2 = cache.put(entry, "id-beta")
        self.assertEqual(d1, d2)
        self.assertEqual(sorted(cache.records_for_digest(d1)),
                         ["id-alpha", "id-beta"])

    def test_fail_closed_no_partial_state(self):
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        before = sorted(p.name for p in store.iterdir())
        for name, _ in sorted(MALFORMED.items()):
            with self.subTest(fixture=name):
                with self.assertRaises(B.BlockKVError):
                    cache.put(load_fixture(name), f"id-{name}")
        after = sorted(p.name for p in store.iterdir())
        self.assertEqual(before, after, "rejected entries must leave no partial state")

    def test_persist_failure_leaves_no_memory_state(self):
        # Amendment 1 KAT (fault injection): put() persists FIRST, so a
        # failed write leaves no memory index, no id binding, no store
        # file, and nothing is served afterwards.
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        entry = load_fixture(VOL_PAIR[0])
        def _boom(digest, entry_id, entry):
            raise OSError("fault injection: disk full")
        cache._persist = _boom
        with self.assertRaises(OSError):
            cache.put(entry, "id-1")
        self.assertEqual(cache._entries, {})
        self.assertEqual(cache._ids, {})
        self.assertIsNone(cache.get(B.canonical_digest(entry), "id-1"))
        self.assertEqual(sorted(p.name for p in store.iterdir()), [])

class TestDurability(unittest.TestCase):
    def _tmp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        return Path(td.name)

    def test_read_after_restart(self):
        store = self._tmp()
        c1 = B.BlockKVCache(store_dir=store)
        for i, name in enumerate(VALID_FIXTURES):
            c1.put(load_fixture(name), f"id-{i}")
        c2 = B.BlockKVCache(store_dir=store).load()
        for i, name in enumerate(VALID_FIXTURES):
            with self.subTest(fixture=name):
                entry = load_fixture(name)
                digest = B.canonical_digest(entry)
                self.assertEqual(c2.get(digest, f"id-{i}"), entry)
                self.assertEqual(B.validate_entry(c2.get(digest, f"id-{i}")), digest)

    def test_interrupted_write_stranded_tmp_never_served(self):
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        entry = load_fixture(VOL_PAIR[0])
        digest = cache.put(entry, "id-1")
        stranded = store / "stranded.tmp"
        stranded.write_text("{ partial garbage", encoding="utf-8")
        reloaded = B.BlockKVCache(store_dir=store).load()
        self.assertEqual(reloaded.get(digest, "id-1"), entry,
                         "intact record served, stranded tmp ignored")

    def test_truncated_record_refused_fail_closed(self):
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        entry = load_fixture(VOL_PAIR[0])
        digest = cache.put(entry, "id-1")
        record = store / f"{digest}.id-1{B.RECORD_SUFFIX}"
        raw = record.read_text(encoding="utf-8")
        record.write_text(raw[: len(raw) // 2], encoding="utf-8")
        reloaded = B.BlockKVCache(store_dir=store)
        with self.assertRaises(B.BlockKVError):
            reloaded.get(digest, "id-1")

    def test_corrupt_record_refused_intact_records_served(self):
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        good = load_fixture(VOL_PAIR[0])
        d_good = cache.put(good, "id-good")
        other = load_fixture(PAYLOAD_PAIR[1])
        d_other = cache.put(other, "id-other")
        record = store / f"{d_other}.id-other{B.RECORD_SUFFIX}"
        record.write_text("not json at all", encoding="utf-8")
        reloaded = B.BlockKVCache(store_dir=store)
        self.assertEqual(reloaded.get(d_good, "id-good"), good,
                         "intact record still served")
        with self.assertRaises(B.BlockKVError):
            reloaded.get(d_other, "id-other")

    def test_corrupt_record_fails_entire_reload_no_partial_state(self):
        # Amendment 3 KAT (explicit policy): one corrupt record fails the
        # ENTIRE restart reload closed and is never served; the two-phase
        # rebuild leaves no partial index even though the intact record
        # was seen first. Direct per-record lookups stay per-record
        # fail-closed: intact served, corrupt refused.
        store = self._tmp()
        cache = B.BlockKVCache(store_dir=store)
        good = load_fixture(VOL_PAIR[0])
        d_good = cache.put(good, "id-good")
        other = load_fixture(PAYLOAD_PAIR[1])
        d_other = cache.put(other, "id-other")
        victim = store / f"{d_good}.id-good{B.RECORD_SUFFIX}"
        victim.write_text("not json at all", encoding="utf-8")
        reloaded = B.BlockKVCache(store_dir=store)
        with self.assertRaises(B.BlockKVError):
            reloaded.load()
        self.assertEqual(reloaded._entries, {},
                         "failed reload must leave no partial index")
        self.assertEqual(reloaded._ids, {})
        self.assertEqual(reloaded.get(d_other, "id-other"), other,
                         "per-record lookup stays per-record fail-closed")
        with self.assertRaises(B.BlockKVError):
            reloaded.get(d_good, "id-good")

    def test_path_and_filename_independence(self):
        store1, store2 = self._tmp(), self._tmp()
        entry = load_fixture(VOL_PAIR[0])
        d1 = B.BlockKVCache(store_dir=store1).put(entry, "id-x")
        d2 = B.BlockKVCache(store_dir=store2).put(entry, "id-x")
        self.assertEqual(d1, d2, "storage path must not affect identity")
        # rename the record file: identity comes from content, not the name
        record = next(p for p in store1.iterdir() if p.name.endswith(B.RECORD_SUFFIX))
        renamed = store1 / ("renamed-arbitrarily" + B.RECORD_SUFFIX)
        record.rename(renamed)
        reloaded = B.BlockKVCache(store_dir=store1).load()
        self.assertEqual(reloaded.get(d1, "id-x"), entry,
                         "a renamed record must still load by content identity")


class TestMalformedMirror(unittest.TestCase):
    """The rung2 malformed expectations must hold identically for the
    production validator."""

    def test_all_malformed_fixtures_rejected_with_expected_error(self):
        for name, expected in sorted(MALFORMED.items()):
            with self.subTest(fixture=name):
                with self.assertRaises(B.BlockKVError) as cm:
                    B.validate_entry(load_fixture(name))
                self.assertIn(expected, str(cm.exception))

    def test_unsupported_schema_rejected(self):
        entry = load_fixture(VOL_PAIR[0])
        entry["schema"] = "szl.blockkv.state/v9"
        with self.assertRaises(B.BlockKVError):
            B.validate_entry(entry)


if __name__ == "__main__":
    unittest.main()
