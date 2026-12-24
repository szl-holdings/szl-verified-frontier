"""quartet_receipts: reference implementation of the szl.quartet.receipt.v1 record.

stdlib + cryptography only. No estate-internal imports. The signed payload is
defined NORMATIVELY in canonical.py; verifier/verify.py re-implements it
independently and must never import this package.
"""
from .canonical import canonical_bytes, signed_message, DOMAIN_PREFIX
from .receipt import build, validate_semantics, derive_status
from .signing import sign_receipt, verify_signature, load_key_registry

__all__ = [
    "canonical_bytes", "signed_message", "DOMAIN_PREFIX",
    "build", "validate_semantics", "derive_status",
    "sign_receipt", "verify_signature", "load_key_registry",
]
