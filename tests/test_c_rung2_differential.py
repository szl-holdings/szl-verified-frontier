"""Rung C PR#2: block-KV cache differential harness + adversarial KATs.

Scope per the amended Kimi ruling (audit/c/rung2-spec.md): this module is a
DIFFERENTIAL AND ADVERSARIAL test harness over the EXISTING frozen substrate.
It introduces no production store, no production cache, and no production
serializer. The canonical-form reference below is a TEST-SCOPE realization of
the szl.blockkv.canonical/v1 spec; it is the pinned golden reference the PR#3
production implementation must reproduce bit-exactly, never a production TCB.
Grounded in the landed rung-D receipts (base 26bf6eeb) and rung-C PR#1 files.
"""

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "audit"
FIXTURES = AUDIT / "c" / "cache-differential" / "fixtures"
GOLDEN = AUDIT / "c" / "cache-differential" / "rung2-golden.json"
RECEIPTS = AUDIT / "receipts" / "szl-verified-frontier"
PR1_MANIFEST = AUDIT / "c" / "c-rung1.manifest.json"
RUNG2_MANIFEST = AUDIT / "c" / "rung2-manifest.json"

CANONICAL_TAG = b"szl.blockkv.v1|"
CANONICAL_FIELDS = ("contract", "kernel_version", "fp_mode", "platform",
                    "payload_sha256", "grounding_receipts")
ENTRY_REQUIRED = ("artifact_sha256", "contract", "kernel_version", "fp_mode",
                  "platform", "payload_sha256", "grounding_receipts", "created_at")


def _lp(raw: bytes) -> bytes:
    return len(raw).to_bytes(4, "big") + raw


def canonical_entry_bytes(entry: dict) -> bytes:
    """szl.blockkv.canonical/v1: fixed field order, 4-byte BE length prefixes,
    UTF-8, grounding_receipts sorted lexicographically, created_at excluded
    (volatile), artifact_sha256 excluded (it is the derived key, not input).
    Unrecognised top-level fields are excluded (key coverage is closed).
    """
    out = bytearray(CANONICAL_TAG)
    for name in CANONICAL_FIELDS[:-1]:
        out += _lp(str(entry[name]).encode("utf-8"))
    receipts = sorted(str(r) for r in entry["grounding_receipts"])
    out += len(receipts).to_bytes(4, "big")
    for r in receipts:
        out += _lp(r.encode("utf-8"))
    return bytes(out)


def canonical_digest(entry: dict) -> str:
    return hashlib.sha256(canonical_entry_bytes(entry)).hexdigest()


class EntryError(ValueError):
    pass


def validate_entry(entry: object) -> str:
    """Fail-closed entry validation (KV-005). Returns the canonical digest on
    success, raises EntryError on any malformation. Pure: writes nothing.
    """
    if not isinstance(entry, dict):
        raise EntryError("entry must be an object")
    if not entry:
        raise EntryError("entry is empty")
    schema = entry.get("schema", "szl.blockkv.state/v1")
    if schema != "szl.blockkv.state/v1":
        raise EntryError(f"unsupported schema {schema!r}")
    missing = [f for f in ENTRY_REQUIRED if f not in entry]
    if missing:
        raise EntryError(f"missing required fields {missing}")
    for f in ("artifact_sha256", "payload_sha256"):
        v = entry[f]
        if not isinstance(v, str) or len(v) != 64:
            raise EntryError(f"{f} must be a 64-char string")
        if any(c not in "0123456789abcdef" for c in v):
            raise EntryError(f"{f} must be lowercase hex")
    for f in ("contract", "kernel_version", "fp_mode", "platform", "created_at"):
        if not isinstance(entry[f], str) or not entry[f]:
            raise EntryError(f"{f} must be a non-empty string")
    gr = entry["grounding_receipts"]
    if not isinstance(gr, list) or not gr:
        raise EntryError("grounding_receipts must be a non-empty list")
    if any(not isinstance(r, str) or not r for r in gr):
        raise EntryError("grounding_receipts entries must be non-empty strings")
    digest = canonical_digest(entry)
    if entry["artifact_sha256"] != digest:
        raise EntryError(
            "duplicate-id/collision: recorded artifact_sha256 does not equal "
            "the recomputed canonical digest")
    return digest


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def raw_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


VOL_PAIR = ("volatile_pair_a.json", "volatile_pair_b.json")
PAYLOAD_PAIR = ("payload_pair_a.json", "payload_pair_b.json")
DUP_PAIR = ("duplicate_collision_a.json", "duplicate_collision_b.json")
MALFORMED = {
    "malformed_missing_field.json": "missing required fields",
    "malformed_bad_digest.json": "lowercase hex",
    "malformed_unsupported.json": "unsupported schema",
    "adversarial_empty_receipts.json": "non-empty list",
    "adversarial_empty.json": "entry is empty",
    "duplicate_collision_b.json": "does not equal",
}

class TestCanonicalForm(unittest.TestCase):
    def test_tag_and_length_prefix_shape(self):
        e = load_fixture(VOL_PAIR[0])
        b = canonical_entry_bytes(e)
        self.assertTrue(b.startswith(CANONICAL_TAG))
        self.assertGreater(len(b), len(CANONICAL_TAG))

    def test_insertion_order_independence(self):
        e = load_fixture(VOL_PAIR[0])
        shuffled = {k: e[k] for k in reversed(list(e.keys()))}
        self.assertEqual(canonical_entry_bytes(e), canonical_entry_bytes(shuffled))

    def test_grounding_receipts_order_independence(self):
        e = load_fixture(VOL_PAIR[0])
        shuffled = dict(e)
        shuffled["grounding_receipts"] = list(reversed(e["grounding_receipts"]))
        self.assertEqual(canonical_entry_bytes(e), canonical_entry_bytes(shuffled))

    def test_volatile_pair_differs_only_in_created_at(self):
        # Kimi amend 4: prove field-wise that the volatile pair is identical
        # except for created_at, so the equal-canonical result is attributable
        # to created_at exclusion alone, and the raw bytes really differ.
        a = load_fixture(VOL_PAIR[0])
        b = load_fixture(VOL_PAIR[1])
        self.assertEqual(set(a.keys()), set(b.keys()))
        for f in sorted(a.keys()):
            if f == "created_at":
                self.assertNotEqual(a[f], b[f],
                                    "volatile pair must differ in created_at")
            else:
                self.assertEqual(a[f], b[f],
                                 f"volatile pair must differ only in created_at; differs in {f}")
        self.assertNotEqual((FIXTURES / VOL_PAIR[0]).read_bytes(),
                            (FIXTURES / VOL_PAIR[1]).read_bytes(),
                            "raw fixture bytes must differ")

    def test_unknown_fields_excluded_from_key_coverage(self):
        e = load_fixture(VOL_PAIR[0])
        noisy = dict(e)
        noisy["caller_supplied_id"] = "trust-me"
        noisy["mutable_note"] = "untrusted metadata"
        self.assertEqual(canonical_digest(e), canonical_digest(noisy))


class TestGoldenVectors(unittest.TestCase):
    def test_all_golden_vectors_match(self):
        g = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(g["canonical_spec"], "szl.blockkv.canonical/v1")
        for name, vec in g["vectors"].items():
            with self.subTest(vector=name):
                path = FIXTURES / name
                self.assertEqual(raw_sha256(path), vec["raw_sha256"])
                self.assertEqual(canonical_digest(load_fixture(name)),
                                 vec["canonical_sha256"])
                if name == "duplicate_collision_b.json":
                    # The collision fixture deliberately records another
                    # entry key; integrity must reject it (TestFailClosed).
                    self.assertNotEqual(vec["canonical_sha256"],
                                     load_fixture(name)["artifact_sha256"])
                else:
                    self.assertEqual(vec["canonical_sha256"],
                                     load_fixture(name)["artifact_sha256"])

    def test_volatile_pair_identity(self):
        a, b = (canonical_digest(load_fixture(n)) for n in VOL_PAIR)
        self.assertEqual(a, b, "created_at must not affect the canonical digest")

    def test_payload_pair_divergence(self):
        a, b = (canonical_digest(load_fixture(n)) for n in PAYLOAD_PAIR)
        self.assertNotEqual(a, b, "payload change must change the canonical digest")

    def test_pinned_independent_expected_digests(self):
        # Independent expected public results (Kimi amend 1): literal expected
        # digests pinned in TEST CODE, not read from the golden file or the
        # fixtures, so the differential compares against an independent
        # oracle rather than self-derived expectations.
        pinned = {
            "volatile_pair_a.json":
                "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "volatile_pair_b.json":
                "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "payload_pair_a.json":
                "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "payload_pair_b.json":
                "777c99ccb0167138c70a2dbcbee8e58d8cdeadd0bd76f6319ca7e2adb0f3aad3",
            "duplicate_collision_a.json":
                "c7f34b67c2f1c4c0152c1aa518e7177353ae70a95871c1a0445ea15f70b60149",
            "duplicate_collision_b.json":
                "777c99ccb0167138c70a2dbcbee8e58d8cdeadd0bd76f6319ca7e2adb0f3aad3",
        }
        for name, expected in sorted(pinned.items()):
            with self.subTest(fixture=name):
                self.assertEqual(canonical_digest(load_fixture(name)), expected)

    def test_golden_persisted_bytes_exact(self):
        # Actual persisted representation compared byte-for-byte against
        # COMMITTED expected bytes (canonical_hex), not merely digests
        # (Kimi amend 2).
        g = json.loads(GOLDEN.read_text(encoding="utf-8"))
        for name, vec in g["vectors"].items():
            with self.subTest(vector=name):
                self.assertIn("canonical_hex", vec)
                expected = bytes.fromhex(vec["canonical_hex"])
                actual = canonical_entry_bytes(load_fixture(name))
                self.assertEqual(actual, expected)
                self.assertEqual(hashlib.sha256(actual).hexdigest(),
                                 vec["canonical_sha256"])


class TestRawReceiptHashForbidden(unittest.TestCase):
    """KV-004 / INV-006, measured: raw file digests include volatile created_at
    and differ across otherwise-identical entries; the canonical digest does
    not. Raw receipt hashes are therefore forbidden as cache keys."""

    def test_raw_differs_canonical_identical(self):
        ra = raw_sha256(FIXTURES / VOL_PAIR[0])
        rb = raw_sha256(FIXTURES / VOL_PAIR[1])
        self.assertNotEqual(ra, rb)
        self.assertEqual(canonical_digest(load_fixture(VOL_PAIR[0])),
                         canonical_digest(load_fixture(VOL_PAIR[1])))


class TestFailClosed(unittest.TestCase):
    """KV-005: every malformation must be rejected with the expected error
    class; validation is pure, so no partial state can be written."""

    def test_valid_fixtures_accept(self):
        for name in VOL_PAIR + PAYLOAD_PAIR + (DUP_PAIR[0],):
            with self.subTest(fixture=name):
                digest = validate_entry(load_fixture(name))
                self.assertEqual(digest, load_fixture(name)["artifact_sha256"])

    def test_malformed_rejected_with_expected_error(self):
        for name, expected in sorted(MALFORMED.items()):
            with self.subTest(fixture=name):
                with self.assertRaises(EntryError) as cm:
                    validate_entry(load_fixture(name))
                self.assertIn(expected, str(cm.exception))

    def test_duplicate_id_collision_rejected(self):
        # Kimi amend 5: detect equal claimed ID with UNEQUAL recomputed key
        # by recomputation, not by trusting the stated fixture hashes.
        a = load_fixture(DUP_PAIR[0])
        b = load_fixture(DUP_PAIR[1])
        claimed = b["artifact_sha256"]
        self.assertEqual(a["artifact_sha256"], claimed,
                         "fixture preconditions: both claim the same key")
        self.assertNotEqual(a["payload_sha256"], b["payload_sha256"])
        recomputed = canonical_digest(b)
        self.assertNotEqual(recomputed, claimed,
                            "recomputed key must differ from the claimed key")
        self.assertNotEqual(recomputed, canonical_digest(a),
                            "recomputed key must differ from entry a key")
        with self.assertRaises(EntryError) as cm:
            validate_entry(b)
        self.assertIn("does not equal", str(cm.exception))


INVENTORY_DIR = AUDIT / "d" / "state-inventory"

def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=60)


class TestExistingSubstrateUnchanged(unittest.TestCase):
    """Differential guard: the EXISTING frozen substrate (imported unchanged)
    must keep failing closed on its own golden negatives and keep accepting
    its positive golden and the real inventory. Also proves no-partial-state
    at the CLI level: a rejected input writes no receipt file."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(INVENTORY_DIR / "validator"))

    def test_state_inventory_goldens_unchanged(self):
        import validate as V
        golden = INVENTORY_DIR / "golden"
        pos = json.loads((golden / "positive-minimal.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(V.validate_inventory(pos["inventory"]), [])
        negatives = sorted(golden.glob("negative-*.json"))
        self.assertGreaterEqual(len(negatives), 5)
        for path in negatives:
            with self.subTest(golden=path.name):
                g = json.loads(path.read_text(encoding="utf-8"))
                errors = V.validate_inventory(g["inventory"])
                self.assertTrue(errors, f"{path.name} must be rejected")
                self.assertTrue(any(g["expected_error_substr"] in e
                                    for e in errors))

    def test_real_inventory_still_validates(self):
        import validate as V
        errors, digest = V.validate_canonical_file(
            INVENTORY_DIR / "pass-01.inventory.json")
        self.assertEqual(errors, [])
        self.assertEqual(len(digest), 64)

    def test_validator_cli_negatives_write_no_receipt(self):
        # Kimi amend 7: negative receipt emission executed for EVERY golden
        # negative (including the truncated/invalid-digest case) plus an
        # inline unsupported-schema inventory; each must exit nonzero, print
        # its expected error, and write NO receipt file.
        import tempfile
        negatives = sorted((INVENTORY_DIR / "golden").glob("negative-*.json"))
        self.assertGreaterEqual(len(negatives), 5)
        with tempfile.TemporaryDirectory() as td:
            unsupported = Path(td) / "unsupported-schema.inventory.json"
            unsupported.write_text(json.dumps({
                "schema": "szl.unknown-state/v9",
                "entries": []
            }), encoding="utf-8")
            cases = [(p.name, json.loads(p.read_text(encoding="utf-8")))
                     for p in negatives]
            for name, g in cases:
                with self.subTest(case=name):
                    inv = Path(td) / f"inv-{name}"
                    inv.write_text(json.dumps(g["inventory"]), encoding="utf-8")
                    receipt = Path(td) / f"receipt-{name}.json"
                    r = subprocess.run(
                        [sys.executable, str(INVENTORY_DIR / "validator" / "validate.py"),
                         "--emit-receipt", str(receipt), str(inv)],
                        capture_output=True, text=True, timeout=60)
                    self.assertNotEqual(r.returncode, 0,
                                        f"{name} must exit nonzero")
                    self.assertIn(g["expected_error_substr"],
                                   r.stderr + r.stdout,
                                   f"{name} must report its expected error")
                    self.assertFalse(receipt.exists(),
                                     f"{name} must not write a partial receipt")
            with self.subTest(case="unsupported-schema-inline"):
                receipt = Path(td) / "receipt-unsupported.json"
                r = subprocess.run(
                    [sys.executable, str(INVENTORY_DIR / "validator" / "validate.py"),
                     "--emit-receipt", str(receipt), str(unsupported)],
                    capture_output=True, text=True, timeout=60)
                self.assertNotEqual(r.returncode, 0,
                                    "unsupported schema must exit nonzero")
                self.assertFalse(receipt.exists(),
                                 "unsupported schema must not write a partial receipt")

    def test_receipt_chain_green(self):
        r = subprocess.run([sys.executable, "audit/tools/validate_receipts.py"],
                           cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0,
                         f"receipt chain must stay green: {r.stdout[-200:]}")


class TestFrozenBasesAndReceiptFacts(unittest.TestCase):
    """KV-007 / KV-003 / KV-001 / KV-002 at data level, from the LANDED
    receipts only: no measurement is re-run here, the frozen recorded facts
    are asserted so any drift is caught."""

    def _receipt(self, name):
        return json.loads((RECEIPTS / name).read_text(encoding="utf-8"))

    def _check(self, receipt, name):
        for c in receipt["checks"]:
            if c["name"] == name:
                self.assertTrue(c["ok"], f"check {name} must be ok")
                return c
        self.fail(f"check {name} missing from receipt")

    def test_pr1_pins(self):
        m = json.loads(PR1_MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(m["main_commit_at_authoring"],
                         "2af7690773c553c99a8cc6e3c950aafcc1660088")
        self.assertEqual(m["frozen_d_base"],
                         "26bf6eebc29e756b1d3e37268965f3a4a3635d2d")

    def test_landed_receipts_pin_frozen_base(self):
        for name in ("pass05_rust_differentials.json",
                     "pass07_determinism.json"):
            with self.subTest(receipt=name):
                rec = self._receipt(name)
                self.assertEqual(rec["base_commit"],
                                 "26bf6eebc29e756b1d3e37268965f3a4a3635d2d")
                self._check(rec, "expect_base_enforced")

    def test_kv003_determinism_witness(self):
        rec = self._receipt("pass07_determinism.json")
        hashes = set()
        for run in ("determinism_run1", "determinism_run2", "determinism_run3"):
            c = self._check(rec, run)
            hashes.add(c["detail"].split("artifact_sha256=")[1].split()[0])
        self.assertEqual(len(hashes), 1,
                         "3 runs must record one identical artifact sha")
        self._check(rec, "deterministic_artifact_identical_3_runs")
        self._check(rec, "exactly_three_runs_no_retry")

    def test_kv001_kv002_differential_envelopes(self):
        rec = self._receipt("pass05_rust_differentials.json")
        dot = self._check(rec, "dot_frozen_outcome")
        self.assertIn("40a95d81a98ef607", dot["detail"])
        tmm = self._check(rec, "tmm_frozen_outcome")
        self.assertIn("361", tmm["detail"])
        self._check(rec, "differential_dot_exit_zero")
        self._check(rec, "differential_tmm_exit_zero")


class TestBasePinning(unittest.TestCase):
    """KV-007: pins are git BLOB identities (never smudged worktree bytes) and
    PR#1 is an ancestor of this branch; skipped with a loud message only when
    git is genuinely unavailable."""

    BASE_COMMIT = "d2c20df669f3e89a838cb2249aa85c159afc5aa7"
    PR1_COMMIT = "2af7690773c553c99a8cc6e3c950aafcc1660088"

    @classmethod
    def _git_available(cls):
        return _git("--version").returncode == 0

    @classmethod
    def _ensure_commit(cls, sha):
        # True iff the commit object is present locally, fetching it from
        # origin (depth 300) if a shallow clone lacks it. Never invents
        # history: unresolvable absence is reported to the caller as False.
        r = _git("cat-file", "-e", sha + "^{commit}")
        if r.returncode == 0:
            return True
        _git("fetch", "--depth=300", "origin", sha)
        return _git("cat-file", "-e", sha + "^{commit}").returncode == 0

    @classmethod
    def _history_deep_enough_for_merge_base(cls):
        # merge-base --is-ancestor cannot decide across disconnected shallow
        # history even when both objects are present (GitHub Actions
        # checkouts are shallow). Deepen once; True iff history is now deep
        # enough that a merge-base result is PROOF, absence-of-proof stays
        # a loud skip, never a silent pass.
        r = _git("rev-parse", "--is-shallow-repository")
        if r.returncode != 0:
            return False
        if r.stdout.strip() != "true":
            return True
        _git("fetch", "--unshallow", "origin")
        r2 = _git("rev-parse", "--is-shallow-repository")
        return r2.returncode == 0 and r2.stdout.strip() != "true"

    def _blob_sha_at(self, revision, path):
        r = _git("rev-parse", revision + ":" + path)
        self.assertEqual(r.returncode, 0,
                         f"cannot resolve blob for {path} at {revision}")
        return r.stdout.strip()

    def test_substrate_blob_pins_at_head_and_base(self):
        # Kimi amend 6: pins must resolve at the FROZEN BASE commit too, not
        # only at HEAD (blob-not-worktree doctrine; base d2c20df6). Later rungs
        # may legitimately evolve substrate files: the FROZEN BASE side proves
        # the original substrate is intact, and any file evolved by a later
        # rung is recorded in that rung's manifest (evolved_substrate_at_head)
        # and asserted at its recorded HEAD blob instead.
        if not self._git_available():
            self.skipTest("git unavailable: base-pin check skipped")
        if not self._ensure_commit(self.BASE_COMMIT):
            self.skipTest("base commit unresolvable even after fetch: base-pin check skipped")
        m = json.loads(RUNG2_MANIFEST.read_text(encoding="utf-8"))
        evolved = {}
        rung3_manifest = AUDIT / "c" / "rung3-manifest.json"
        if rung3_manifest.exists():
            evolved = json.loads(rung3_manifest.read_text(encoding="utf-8")
                                ).get("evolved_substrate_at_head", {})
        for path, pin in m["substrate_blob_pins"].items():
            with self.subTest(path=path):
                self.assertEqual(self._blob_sha_at(self.BASE_COMMIT, path), pin,
                                 "pin must belong to the frozen base commit")
                if path in evolved:
                    self.assertEqual(self._blob_sha_at("HEAD", path), evolved[path],
                                     f"{path} evolved by rung3; HEAD blob must match the rung3 manifest record")
                else:
                    self.assertEqual(self._blob_sha_at("HEAD", path), pin)

    def test_pr1_is_ancestor(self):
        # Kimi amend 3: skip is reserved for genuinely unavailable git or
        # unresolvable history; a present-but-not-ancestor commit FAILS.
        if not self._git_available():
            self.skipTest("git unavailable: ancestor check skipped")
        if not self._ensure_commit(self.PR1_COMMIT):
            self.skipTest("PR#1 commit unresolvable even after fetch: ancestor check skipped")
        if not self._history_deep_enough_for_merge_base():
            self.skipTest("history too shallow to prove ancestry even after deepen: ancestor check skipped")
        r = _git("merge-base", "--is-ancestor", self.PR1_COMMIT, "HEAD")
        self.assertEqual(r.returncode, 0,
                         "PR#1 commit present with deep history but NOT an ancestor: genuine failure")


if __name__ == "__main__":
    unittest.main()
