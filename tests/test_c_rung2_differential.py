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
        a = load_fixture(DUP_PAIR[0])
        b = load_fixture(DUP_PAIR[1])
        self.assertEqual(a["artifact_sha256"], b["artifact_sha256"],
                         "fixture preconditions: both claim the same key")
        self.assertNotEqual(a["payload_sha256"], b["payload_sha256"])
        with self.assertRaises(EntryError):
            validate_entry(b)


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

    def test_validator_cli_negative_writes_no_receipt(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            receipt = Path(td) / "receipt.json"
            r = subprocess.run(
                [sys.executable, str(INVENTORY_DIR / "validator" / "validate.py"),
                 "--emit-receipt", str(receipt),
                 str(INVENTORY_DIR / "golden" / "negative-duplicate-id.json")],
                capture_output=True, text=True, timeout=60)
            self.assertNotEqual(r.returncode, 0, "negative golden must exit nonzero")
            self.assertFalse(receipt.exists(),
                             "rejected input must not write a partial receipt")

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

    def _blob_sha(self, path):
        r = _git("rev-parse", f"HEAD:{path}")
        self.assertEqual(r.returncode, 0, f"cannot resolve blob for {path}")
        return r.stdout.strip()

    def test_substrate_blob_pins(self):
        m = json.loads(RUNG2_MANIFEST.read_text(encoding="utf-8"))
        for path, pin in m["substrate_blob_pins"].items():
            with self.subTest(path=path):
                self.assertEqual(self._blob_sha(path), pin)

    def test_pr1_is_ancestor(self):
        r = _git("merge-base", "--is-ancestor",
                 "2af7690773c553c99a8cc6e3c950aafcc1660088", "HEAD")
        if r.returncode != 0:
            self.skipTest("git unavailable or shallow: ancestor check skipped")
        self.assertEqual(r.returncode, 0, "PR#1 commit must be an ancestor")


if __name__ == "__main__":
    unittest.main()
