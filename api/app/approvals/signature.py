"""Pure Ed25519 approval-signature check shared by SQL approvals and the gate.

Dependency-free on purpose (no executor, no DB): decode the base64url public key and signature,
build the signed message exactly as `app.eye.canonical.signed_message` does, verify.
"""

from __future__ import annotations

import base64
import binascii

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

SIGN_PREFIX = "HELIOS-APPROVAL-v1\n"
BAD_SIGNATURE_MESSAGE = "The signature does not verify for this action under a registered key."


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def is_public_key(public_key: str) -> bool:
    """True when `public_key` is 32 bytes of base64url."""
    try:
        return len(b64url_decode(public_key)) == 32
    except (binascii.Error, ValueError):
        return False


def signed_message(action_hash_hex: str) -> bytes:
    return (SIGN_PREFIX + action_hash_hex).encode("ascii")


def is_valid(public_key: str | None, action_hash_hex: str, signature_b64: str) -> bool:
    """False for an unknown key (None), malformed input or a signature that does not verify."""
    if public_key is None:
        return False
    try:
        VerifyKey(b64url_decode(public_key)).verify(signed_message(action_hash_hex), b64url_decode(signature_b64))
    except (BadSignatureError, binascii.Error, ValueError, TypeError):
        return False
    return True
