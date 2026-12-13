"""Regression coverage for manifest replay and tampering."""
import hashlib
import json
import unittest

from tools.verify_release_manifest import MAX_BYTES, verify_manifest


class ReleaseManifestTests(unittest.TestCase):
    def setUp(self):
        self.identity = {
            "repo": "szl-holdings/szl-verified-frontier",
            "tag": "v0.1.0",
            "head_sha": "a" * 40,
        }
        self.manifest = {
            "schema": "szl.release-manifest/v1",
            **self.identity,
            "generated_at_utc": "2026-12-12T11:08:55Z",
        }

    def encode(self, **changes):
        return json.dumps({**self.manifest, **changes}).encode("utf-8")

    def test_valid_manifest_and_expected_digest(self):
        data = self.encode()
        result = verify_manifest(data, **self.identity, sha256=hashlib.sha256(data).hexdigest())
        self.assertEqual(result["status"], "IDENTITY_VERIFIED")
        self.assertTrue(result["expected_digest_checked"])
        self.assertFalse(result["signature_verified"])

    def test_no_expected_digest_is_explicit(self):
        result = verify_manifest(self.encode(), **self.identity)
        self.assertFalse(result["expected_digest_checked"])
        self.assertFalse(result["signature_verified"])

    def test_replay_from_other_repo_tag_or_commit_is_rejected(self):
        for change in (
            {"repo": "another/project"}, {"tag": "v0.0.9"}, {"head_sha": "b" * 40},
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "identity mismatch"):
                verify_manifest(self.encode(**change), **self.identity)

    def test_duplicate_keys_rejected_even_if_equal(self):
        data = self.encode()[:-1] + b', "tag": "v0.1.0"}'
        with self.assertRaises(ValueError):
            verify_manifest(data, **self.identity)

    def test_schema_type_and_unknown_fields_rejected(self):
        for change in ({"schema": "v2"}, {"tag": 1}, {"extra": "unexpected"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_manifest(self.encode(**change), **self.identity)

    def test_missing_field(self):
        del self.manifest["generated_at_utc"]
        with self.assertRaises(ValueError):
            verify_manifest(self.encode(), **self.identity)

    def test_bad_timestamp(self):
        for stamp in ("2026-02-30T00:00:00Z", "2026-12-12T11:08:55+00:00", "yesterday"):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                verify_manifest(self.encode(generated_at_utc=stamp), **self.identity)

    def test_tampered_bytes_rejected_by_expected_digest(self):
        data = self.encode()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            verify_manifest(data + b"\n", **self.identity, sha256=hashlib.sha256(data).hexdigest())

    def test_invalid_inputs_and_size_limit(self):
        for data in (b"", b"\xff", b"[]", b"{", b"x" * (MAX_BYTES + 1)):
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                verify_manifest(data, **self.identity)

    def test_short_expected_git_sha_rejected(self):
        identity = {**self.identity, "head_sha": "aaaaaaa"}
        with self.assertRaises(ValueError):
            verify_manifest(self.encode(head_sha="aaaaaaa"), **identity)


if __name__ == "__main__":
    unittest.main()
