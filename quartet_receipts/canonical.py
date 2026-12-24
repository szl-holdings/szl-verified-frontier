"""NORMATIVE canonical serialization for szl.quartet.receipt.v1.

Protocol (normative; any conforming implementation MUST produce byte-identical output):
  payload_bytes = json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
  signed message = DOMAIN_PREFIX + b"\x00" + payload_bytes, where the payload is the
  complete receipt with signature.value removed (algorithm and key_id retained).

Byte-exact test vectors live in scripts/test_quartet_receipts.py; an implementation
that disagrees with a vector is non-conforming, whatever its language.
"""
import json

SCHEMA_ID = "szl.quartet.receipt.v1"
DOMAIN_PREFIX = SCHEMA_ID.encode("ascii")


def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def signed_message(receipt):
    """The exact bytes signed / verified. signature.value is removed;
    signature.algorithm and signature.key_id stay in the signed payload so the
    key identity is authenticated by the signature itself."""
    if not isinstance(receipt, dict):
        raise TypeError("receipt must be a dict")
    sig = receipt.get("signature")
    if not isinstance(sig, dict) or "algorithm" not in sig or "key_id" not in sig:
        raise ValueError("signature block missing algorithm/key_id")
    payload = dict(receipt)
    sig_copy = dict(sig)
    sig_copy.pop("value", None)
    payload["signature"] = sig_copy
    return DOMAIN_PREFIX + b"\x00" + canonical_bytes(payload)
