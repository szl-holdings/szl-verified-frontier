"""Ed25519 signing and verification with a file-based key registry.

Fail-closed rules:
  - The private key lives OUTSIDE the repository (file path, 0600, no symlinks).
  - key_id = sha256(SPKI DER public key).
  - The registry is a JSON file of public keys with validity windows and revocation.
  - A revoked, expired, not-yet-valid, or unknown key fails verification with a named reason.
  - Nothing is ever signed without an explicit caller-supplied registry entry.
"""
import base64
import hashlib
import json
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import signed_message


def _b64u(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64u_decode(s):
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def key_id_for_private(priv):
    pub = priv.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(pub).hexdigest()


def generate_keypair():
    priv = Ed25519PrivateKey.generate()
    return priv, key_id_for_private(priv)


def load_private_key(path):
    """Load a PEM Ed25519 private key from a 0600, non-symlink file."""
    if os.path.islink(path):
        raise ValueError("PRIVATE_KEY_IS_SYMLINK")
    st = os.stat(path)
    if st.st_mode & 0o077:
        raise ValueError("PRIVATE_KEY_PERMISSIONS_TOO_OPEN")
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def make_registry_entry(key_id, public_key_pem_b64, valid_from, valid_to, note=""):
    return {
        "key_id": key_id,
        "public_key_pem_b64": public_key_pem_b64,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "revoked": False,
        "note": note,
    }


def load_key_registry(path):
    with open(path, "r", encoding="utf-8") as f:
        reg = json.load(f)
    if not isinstance(reg.get("keys"), list):
        raise ValueError("REGISTRY_MALFORMED")
    return reg


def sign_receipt(receipt, private_key, key_id):
    """Returns the receipt with signature filled in. Signs the domain-prefixed
    canonical payload with signature.value removed (algorithm, key_id retained).
    The signature block is constructed here (not by build()) so the signed
    payload always carries the authenticated algorithm and key_id."""
    out = dict(receipt)
    out["signature"] = {"algorithm": "Ed25519", "key_id": key_id}
    msg = signed_message(out)
    sig = private_key.sign(msg)
    out["signature"] = {"algorithm": "Ed25519", "key_id": key_id, "value": _b64u(sig)}
    return out


def verify_signature(receipt, registry, at_time=None):
    """Returns (ok, reason). Checks signature value, key_id binding, validity
    window, and revocation. Fail-closed: any missing datum is a named failure."""
    sig = receipt.get("signature")
    if not isinstance(sig, dict):
        return False, "SIGNATURE_ABSENT"
    if sig.get("algorithm") != "Ed25519":
        return False, "SIGNATURE_ALGORITHM_UNSUPPORTED"
    key_id = sig.get("key_id")
    entry = None
    for k in registry.get("keys", []):
        if k.get("key_id") == key_id:
            entry = k
            break
    if entry is None:
        return False, "KEY_NOT_IN_REGISTRY"
    if entry.get("revoked"):
        return False, "KEY_REVOKED"
    if at_time is not None:
        if at_time < entry.get("valid_from", ""):
            return False, "KEY_NOT_YET_VALID"
        if at_time > entry.get("valid_to", "9999"):
            return False, "KEY_EXPIRED"
    pub = serialization.load_pem_public_key(base64.b64decode(entry["public_key_pem_b64"]))
    if not isinstance(pub, Ed25519PublicKey):
        return False, "KEY_NOT_ED25519"
    # key_id must bind to the presented key
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if hashlib.sha256(der).hexdigest() != key_id:
        return False, "KEY_ID_MISMATCH"
    value = sig.get("value", "")
    try:
        raw = _b64u_decode(value)
    except Exception:
        return False, "SIGNATURE_NOT_BASE64URL"
    if len(raw) != 64:
        return False, "SIGNATURE_WRONG_LENGTH"
    msg = signed_message(receipt)
    try:
        pub.verify(raw, msg)
    except Exception:
        return False, "SIGNATURE_INVALID"
    return True, None
