"""Tests for server L402 logic and endpoints."""

import hashlib
import os
import secrets

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DEMO_MODE", "true")

from server.l402 import create_macaroon, generate_root_key, verify_l402_token, verify_macaroon
from server.lnd import DemoInvoiceClient
from server.main import app


# ── Unit tests: l402.py ───────────────────────────────────────────────────────


def test_generate_root_key_length():
    key = generate_root_key()
    assert len(key) == 32


def test_create_and_verify_macaroon():
    root_key = generate_root_key()
    payment_hash = secrets.token_hex(32)
    macaroon_b64 = create_macaroon(payment_hash, root_key)
    recovered = verify_macaroon(macaroon_b64, root_key)
    assert recovered == payment_hash


def test_verify_macaroon_wrong_key():
    root_key = generate_root_key()
    payment_hash = secrets.token_hex(32)
    macaroon_b64 = create_macaroon(payment_hash, root_key)
    wrong_key = generate_root_key()
    assert verify_macaroon(macaroon_b64, wrong_key) is None


def test_verify_l402_token_valid():
    root_key = generate_root_key()
    preimage = secrets.token_bytes(32)
    payment_hash = hashlib.sha256(preimage).hexdigest()
    macaroon_b64 = create_macaroon(payment_hash, root_key)
    auth = f"L402 {macaroon_b64}:{preimage.hex()}"
    assert verify_l402_token(auth, root_key) is True


def test_verify_l402_token_wrong_preimage():
    root_key = generate_root_key()
    preimage = secrets.token_bytes(32)
    payment_hash = hashlib.sha256(preimage).hexdigest()
    macaroon_b64 = create_macaroon(payment_hash, root_key)
    wrong_preimage = secrets.token_bytes(32).hex()
    auth = f"L402 {macaroon_b64}:{wrong_preimage}"
    assert verify_l402_token(auth, root_key) is False


def test_verify_l402_token_malformed():
    root_key = generate_root_key()
    assert verify_l402_token("Bearer token123", root_key) is False
    assert verify_l402_token("", root_key) is False


# ── Integration tests: FastAPI endpoints ──────────────────────────────────────


@pytest.fixture()
def test_client():
    app.state.root_key = generate_root_key()
    app.state.lnd = DemoInvoiceClient()
    with TestClient(app) as c:
        yield c


def test_health(test_client):
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_btc_price_requires_payment(test_client):
    resp = test_client.get("/api/btc/price")
    assert resp.status_code == 402
    assert "L402" in resp.headers.get("www-authenticate", "")


def test_btc_fees_requires_payment(test_client):
    resp = test_client.get("/api/btc/fees")
    assert resp.status_code == 402


def test_report_requires_payment(test_client):
    resp = test_client.get("/api/report/summary")
    assert resp.status_code == 402


@pytest.mark.asyncio
async def test_btc_price_with_valid_token(test_client):
    """Full L402 flow: get 402, extract challenge, build valid token, retry."""
    root_key = app.state.root_key

    resp = test_client.get("/api/btc/price")
    assert resp.status_code == 402
    www_auth = resp.headers["www-authenticate"]

    import re, base64
    import pymacaroons as pymacaroon

    mac_match = re.search(r'macaroon="([^"]+)"', www_auth)
    inv_match = re.search(r'invoice="([^"]+)"', www_auth)
    assert mac_match and inv_match

    macaroon_b64 = mac_match.group(1)
    invoice = inv_match.group(1)

    # Extract preimage from demo invoice
    pre_match = re.search(r"demo_([0-9a-f]{64})", invoice)
    assert pre_match, f"Not a demo invoice: {invoice}"
    preimage_hex = pre_match.group(1)

    auth = f"L402 {macaroon_b64}:{preimage_hex}"
    resp2 = test_client.get("/api/btc/price", headers={"Authorization": auth})
    assert resp2.status_code == 200
    data = resp2.json()
    assert "timestamp" in data
