"""Execute the Rust receipt reader against the exact Python digest functions.

Run: python tests/differential/differential_receipt_jcs.py
The fixture is deterministic and exercises real files, not JSON-only vectors.
"""

import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "python"))
sys.path.insert(0, str(REPO / "scripts"))
from szl_verified_frontier import canonical_jcs as J  # noqa: E402
from szl_verified_frontier import emit_receipt as E  # noqa: E402
from test_receipt_canonicalisation import NESTING_VECTORS  # noqa: E402


def strict_object(pairs):
    """Detect decoded duplicate keys, including escape-equivalent names."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate decoded object key")
        result[key] = value
    return result


def safe_number(text):
    """Bind the reader's strict numeric boundary without mutating E's API."""
    if any(character in text for character in ".eE"):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("non-finite number")
        significand = text.lower().split("e", 1)[0]
        if value == 0.0 and any(character in "123456789" for character in significand):
            raise ValueError("nonzero binary64 underflow")
        if value != 0.0 and value.is_integer() and abs(value) >= 2**53:
            raise ValueError("integral binary64 exceeds safe range")
        return value
    value = int(text)
    if abs(value) > 2**53 - 1:
        raise ValueError("integer exceeds safe range")
    return value


def strict_load(path):
    def string(value):
        if isinstance(value, str):
            value.encode("utf-8")
        elif isinstance(value, dict):
            for key, item in value.items():
                string(key)
                string(item)
        elif isinstance(value, list):
            for item in value:
                string(item)
        return value

    receipt = string(json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=strict_object,
        parse_int=safe_number,
        parse_float=safe_number,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    ))
    if not isinstance(receipt, dict):
        raise ValueError("receipt is not an object")
    missing = [field for field in E.REQUIRED_FIELDS if field not in receipt]
    if missing or receipt.get("schema") != E.SCHEMA:
        raise ValueError("invalid szl-receipt/v1 schema or required fields")
    for field in ("kind", "contract_id", "fp_mode", "backend", "created_at"):
        if not isinstance(receipt[field], str):
            raise ValueError(f"{field} is not a string")
    for field in ("toolchain", "inputs_sha256", "result", "tolerances"):
        if not isinstance(receipt[field], dict):
            raise ValueError(f"{field} is not an object")
    version = receipt["kernel_version"]
    if isinstance(version, bool) or not isinstance(version, int) or not 1 <= version <= 2**53 - 1:
        raise ValueError("kernel_version is not a positive safe integer")
    if not isinstance(receipt["assumptions"], list) or not all(
            isinstance(item, str) for item in receipt["assumptions"]):
        raise ValueError("assumptions is not an array of strings")
    pointer = receipt["prior_receipt"]
    if pointer is not None and (not isinstance(pointer, str) or len(pointer) != 64
                                or any(character not in "0123456789abcdef" for character in pointer)):
        raise ValueError("prior_receipt is not null or a lowercase SHA-256 digest")
    return receipt


def fixture_child(parent):
    child = E.make_receipt(
        "check",
        "szl-verified-frontier/receipt_jcs:v1",
        {"ratio": 51.248178375505404, "epsilon": 0.000001, "unicode": "café"},
        toolchain={"python": "3.12"},
        inputs_sha256={"fixture": hashlib.sha256(b"child").hexdigest()},
        fp_mode="binary64/rfc8785",
        backend="python-reference",
        tolerances={"abs": 0.000001},
        assumptions=["receipt parity fixture only"],
        prior_receipt=E.receipt_sha256(parent),
    )
    child["created_at"] = "2026-12-23T00:00:00+00:00"
    child["result"]["\U00010000"] = "supplementary"
    child["result"]["\ue000"] = "private use"
    child["result"]["del"] = "\u007f"
    child["result"]["lines"] = "\u0085\u2028\u2029"
    return child


def build_reader():
    result = subprocess.run(
        [
            "cargo", "build", "--locked", "--manifest-path", str(REPO / "rust/Cargo.toml"),
            "--bin", "receipt_dump", "--message-format=json-render-diagnostics",
        ],
        cwd=REPO, check=True, stdout=subprocess.PIPE, text=True, timeout=180,
    )
    artifacts = [json.loads(line) for line in result.stdout.splitlines()]
    for artifact in artifacts:
        if (artifact["reason"] == "compiler-artifact"
                and artifact["target"]["name"] == "receipt_dump"
                and artifact.get("executable")):
            return Path(artifact["executable"])
    raise RuntimeError("Cargo did not report the receipt_dump executable")


class ReceiptReaderAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = build_reader()
        cls.parent_path = REPO / "receipts/phase1-demo-certificate-20261201.json"
        cls.parent = strict_load(cls.parent_path)
        cls.child = fixture_child(cls.parent)

    def rust(self, *args, success=True):
        proc = subprocess.run(
            [str(self.reader), *map(str, args)],
            cwd=REPO, capture_output=True, timeout=30,
        )
        if success:
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        else:
            self.assertNotEqual(proc.returncode, 0, proc.stdout.decode("utf-8", "replace"))
        return proc

    def reject(self, path, expected_error):
        proc = self.rust("reject", path)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        output = proc.stdout.decode("utf-8", "strict")
        self.assertTrue(output.startswith("REJECT_OK "), output)
        self.assertIn(expected_error, output)

    def write(self, directory, name, receipt):
        path = Path(directory) / name
        path.write_text(json.dumps(receipt, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n")
        return path

    def check_digest(self, path, receipt, algorithm):
        expected = E.receipt_sha256(receipt) if algorithm == "legacy" else E.receipt_sha256_jcs(receipt)
        proc = self.rust(algorithm, path)
        canonical, digest, trailing = proc.stdout.decode("utf-8").split("\n")
        self.assertEqual(trailing, "")
        expected_bytes = (json.dumps(receipt, sort_keys=True, separators=(",", ":"))
                          if algorithm == "legacy" else J.encode(receipt))
        self.assertEqual(canonical, expected_bytes)
        self.assertEqual(digest, expected)
        return expected

    def test_real_receipt_and_whitespace_invariance(self):
        self.assertEqual(hashlib.sha256(self.parent_path.read_bytes()).hexdigest(),
                         "85cfc0f47e219a72b4c9f0fff1b8dd9a0deb18216be0e3b8032e7aa7ee41554d")
        self.assertEqual(self.check_digest(self.parent_path, self.parent, "legacy"),
                         "050e870fde2288cc892dce9cb0080e1c8540bd24b991b211c1a7462a253c0ee6")
        self.assertEqual(self.check_digest(self.parent_path, self.parent, "jcs"),
                         "8ca15ac714d32f9123283a772b539c3597ecf588067df6f47b730e8357938c36")
        with tempfile.TemporaryDirectory() as directory:
            path = self.write(directory, "formatted.json", self.parent)
            self.assertNotEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                                hashlib.sha256(self.parent_path.read_bytes()).hexdigest())
            self.assertEqual(self.check_digest(path, self.parent, "legacy"),
                             E.receipt_sha256(self.parent))
            self.assertEqual(self.check_digest(path, self.parent, "jcs"),
                             E.receipt_sha256_jcs(self.parent))

    def test_supplementary_keys_and_complete_child(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.write(directory, "child.json", self.child)
            for algorithm in ("legacy", "jcs"):
                self.check_digest(path, self.child, algorithm)
            encoded = J.encode(self.child["result"])
            self.assertIn('"\U00010000"', encoded)
            self.assertLess(encoded.index('"\U00010000"'), encoded.index('"\ue000"'))

    def test_valid_parent_child_chain_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = self.write(directory, "parent.json", self.parent)
            child = self.write(directory, "child.json", self.child)
            legacy = self.rust("legacy", parent, child).stdout.decode().splitlines()
            self.assertEqual(legacy, [E.receipt_sha256(self.parent), E.receipt_sha256(self.child), "CHAIN_OK 2"])
            jcs_child = copy.deepcopy(self.child)
            jcs_child["prior_receipt"] = E.receipt_sha256_jcs(self.parent)
            jcs_path = self.write(directory, "jcs-child.json", jcs_child)
            jcs = self.rust("jcs", parent, jcs_path).stdout.decode().splitlines()
            self.assertEqual(jcs, [E.receipt_sha256_jcs(self.parent), E.receipt_sha256_jcs(jcs_child), "CHAIN_OK 2"])
            tampered = copy.deepcopy(self.child)
            tampered["prior_receipt"] = "0" * 64
            tampered_path = self.write(directory, "tampered.json", tampered)
            self.rust("legacy", parent, tampered_path, success=False)
            changed_parent = copy.deepcopy(self.parent)
            changed_parent["result"]["points"] = 362
            changed_parent_path = self.write(directory, "changed-parent.json", changed_parent)
            self.rust("legacy", changed_parent_path, child, success=False)
            self.rust("jcs", parent, child, success=False)
            self.rust("legacy", child, child, success=False)

    def test_max_finite_and_float_integer_ambiguity_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "integral binary64 exceeds safe range"):
            safe_number("1.7976931348623157e308")
        self.assertEqual(safe_number("1.0"), 1.0)
        self.assertIsInstance(safe_number("1.0"), float)
        for spelling in ("1.7976931348623157e308", "9007199254740992.0"):
            with self.subTest(spelling=spelling), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "unsafe.json"
                self.inject_result(path, self.parent, '{"n":' + spelling + '}')
                with self.assertRaises(ValueError):
                    strict_load(path)
                self.reject(path, "integer-valued binary64 number exceeds the safe range")

    def test_exact_zero_exponents_and_legacy_del_escape(self):
        self.assertIn('"del":"\\u007f"',
                      json.dumps(self.child, sort_keys=True, separators=(",", ":")))
        with tempfile.TemporaryDirectory() as directory:
            path = self.write(directory, "unicode.json", self.child)
            for algorithm in ("legacy", "jcs"):
                self.check_digest(path, self.child, algorithm)
            for index, spelling in enumerate(("0e1", "0.0e-1", "-0e999", "1.0")):
                with self.subTest(spelling=spelling):
                    path = Path(directory) / f"zero-{index}.json"
                    self.inject_result(path, self.parent, '{"n":' + spelling + '}')
                    receipt = strict_load(path)
                    for algorithm in ("legacy", "jcs"):
                        self.check_digest(path, receipt, algorithm)

    def inject_result(self, path, receipt, result_source):
        template = copy.deepcopy(receipt)
        template["result"] = {"reader_fixture": True}
        source = json.dumps(template, sort_keys=True, separators=(",", ":"))
        marker = '"result":{"reader_fixture":true}'
        self.assertEqual(source.count(marker), 1)
        path.write_text(source.replace(marker, '"result":' + result_source),
                        encoding="utf-8", newline="\n")

    def test_malformed_inputs_fail_closed_in_both_executables(self):
        structural = [
            ("", "expected a JSON value"),
            ("{}", "missing required field: schema"),
            ("[]", "not a JSON object"),
            ("null", "not a JSON object"),
            ("{} {}", "trailing content"),
        ]
        cases = [
            ('{"a":1,"a":2}', "duplicate object key"),
            ('{"a":1,"\\u0061":2}', "duplicate object key"),
            ('{"outer":{"a":1,"\\u0061":2}}', "duplicate object key"),
            ('{"a":"\\ud800"}', "lone high surrogate"),
            ('{"a":"\\udfff"}', "lone low surrogate"),
            ('{"a":"\\ud800\\u0041"}', "invalid low surrogate"),
            ('{"a":01}', "leading zero"),
            ('{"a":1.}', "fraction has no digits"),
            ('{"a":1e}', "exponent has no digits"),
            ('{"a":+1}', "expected a JSON value"),
            ('{"a":1e400}', "overflows binary64"),
            ('{"a":1e-4000}', "underflows binary64"),
            ('{"a":2e-324}', "underflows binary64"),
            ('{"a":9007199254740992}', "integer exceeds the safe binary64 range"),
            ('{"a":-9007199254740992}', "integer exceeds the safe binary64 range"),
            ('{"a":9007199254740992.0}', "integer-valued binary64 number exceeds the safe range"),
            ('{"a":9007199254740992.1}', "integer-valued binary64 number exceeds the safe range"),
            ('{"a":tru}', "invalid literal"),
            ('{"a":"\n"}', "unescaped control character"),
        ]
        self.assertEqual(len(cases), 19)
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "does-not-exist.json"
            proc = self.rust("reject", missing, success=False)
            self.assertIn("cannot read", proc.stderr.decode("utf-8"))
            invalid_utf8 = Path(directory) / "invalid-utf8.json"
            invalid_utf8.write_bytes(b"\xff")
            with self.assertRaises(UnicodeError):
                strict_load(invalid_utf8)
            self.reject(invalid_utf8, "not UTF-8")
            for index, (source, error) in enumerate(structural):
                path = Path(directory) / f"structural-{index}.json"
                path.write_text(source, encoding="utf-8", newline="\n")
                with self.assertRaises((ValueError, UnicodeError)):
                    strict_load(path)
                self.reject(path, error)
            for index, (source, error) in enumerate(cases):
                with self.subTest(index=index, source=source):
                    path = Path(directory) / f"bad-{index}.json"
                    self.inject_result(path, self.parent, source)
                    with self.assertRaises((ValueError, UnicodeError)):
                        strict_load(path)
                    self.reject(path, error)

    def test_nesting_limit_is_the_same_in_both_languages(self):
        verdicts = set()
        with tempfile.TemporaryDirectory() as directory:
            for index, (label, value, accepted) in enumerate(NESTING_VECTORS):
                with self.subTest(label=label):
                    verdicts.add(accepted)
                    # The vector is the whole receipt: "a" is an extra member
                    # of the root object, so its levels are the vector's own.
                    receipt = {**self.parent, **value}
                    path = self.write(directory, f"nested-{index}.json", receipt)
                    self.assertEqual(strict_load(path), receipt)
                    if accepted:
                        self.check_digest(path, receipt, "legacy")
                        self.check_digest(path, receipt, "jcs")
                    else:
                        self.reject(path, "JSON nesting exceeds 128 levels")
                        with self.assertRaisesRegex(J.CanonicalisationError,
                                                    "nesting exceeds 128 levels"):
                            E.receipt_sha256_jcs(receipt)
        self.assertEqual(verdicts, {True, False})

    def test_python_producer_field_contract(self):
        produced = E.make_receipt(
            "check", "szl-verified-frontier/receipt_jcs:v1", {"ok": True},
            prior_receipt=E.receipt_sha256(self.parent),
        )
        self.assertEqual(produced["schema"], E.SCHEMA)
        self.assertEqual(produced["kernel_version"], 1)
        self.assertEqual(produced["prior_receipt"], E.receipt_sha256(self.parent))
        self.assertEqual(set(E.REQUIRED_FIELDS), set(produced))
        self.assertEqual(len(E.REQUIRED_FIELDS), 13)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReceiptReaderAcceptance)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"RECEIPT_ACCEPTANCE tests={result.testsRun} failures={len(result.failures)} errors={len(result.errors)}")
    raise SystemExit(not result.wasSuccessful())
