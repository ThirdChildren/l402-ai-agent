"""Macaroon issuance and L402 token verification."""

import hashlib
import os
import base64
import binascii
from typing import Optional

import pymacaroons as pymacaroon


def generate_root_key() -> bytes:
    """Generate a 32-byte random root key."""
    return os.urandom(32)


def create_macaroon(payment_hash: str, root_key: bytes, caveats: list[str] | None = None) -> str:
    """
    Create a macaroon with payment_hash as identifier.

    Embeds payment_hash in the identifier so stateless verification can extract
    it without a database lookup. Returns base64-encoded serialized macaroon.
    """
    if caveats is None:
        caveats = []

    m = pymacaroon.Macaroon(
        location="l402-server",
        identifier=payment_hash,
        key=root_key,
    )
    for caveat in caveats:
        m.add_first_party_caveat(caveat)

    serialized = m.serialize()
    return base64.b64encode(serialized.encode()).decode()


def verify_macaroon(macaroon_b64: str, root_key: bytes) -> Optional[str]:
    """
    Verify macaroon signature against root_key.

    Returns the payment_hash (macaroon identifier) if valid, else None.
    """
    try:
        serialized = base64.b64decode(macaroon_b64).decode()
        m = pymacaroon.Macaroon.deserialize(serialized)
        v = pymacaroon.Verifier()
        # Allow any first-party caveat (we only issue known ones)
        v.satisfy_general(lambda _: True)
        v.verify(m, root_key)
        return m.identifier
    except Exception:
        return None


def verify_l402_token(auth_header: str, root_key: bytes) -> bool:
    """
    Parse and verify an L402 Authorization header.

    Expected format: 'L402 <macaroon_b64>:<preimage_hex>'

    Verifies:
      1. Macaroon signature against root_key
      2. sha256(preimage) == payment_hash embedded in macaroon identifier
    """
    try:
        scheme, credentials = auth_header.split(" ", 1)
        if scheme != "L402":
            return False

        macaroon_b64, preimage_hex = credentials.rsplit(":", 1)

        payment_hash = verify_macaroon(macaroon_b64, root_key)
        if payment_hash is None:
            return False

        preimage_bytes = binascii.unhexlify(preimage_hex)
        computed_hash = hashlib.sha256(preimage_bytes).hexdigest()

        return computed_hash == payment_hash
    except Exception:
        return False
