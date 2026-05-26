"""Tests for L402Client and TokenCache."""

import hashlib
import secrets

import pytest

from client.token_cache import TokenCache


# ── TokenCache ────────────────────────────────────────────────────────────────


def test_cache_set_and_get():
    cache = TokenCache()
    cache.set("http://example.com/api", "L402 abc:def")
    assert cache.get("http://example.com/api") == "L402 abc:def"


def test_cache_miss():
    cache = TokenCache()
    assert cache.get("http://example.com/other") is None


def test_cache_invalidate():
    cache = TokenCache()
    cache.set("http://example.com/api", "L402 abc:def")
    cache.invalidate("http://example.com/api")
    assert cache.get("http://example.com/api") is None


def test_cache_file_persistence(tmp_path):
    cache_file = str(tmp_path / "tokens.json")
    cache = TokenCache(cache_file=cache_file)
    cache.set("http://example.com/api", "L402 x:y")

    cache2 = TokenCache(cache_file=cache_file)
    assert cache2.get("http://example.com/api") == "L402 x:y"


# ── DemoPaymentClient ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_demo_payment_client_extracts_preimage():
    from client.lnd import DemoPaymentClient

    preimage = secrets.token_bytes(32)
    payment_hash = hashlib.sha256(preimage).hexdigest()
    fake_bolt11 = f"lnbcrt1n1demo_{preimage.hex()}"

    client = DemoPaymentClient()
    recovered_preimage_hex = await client.pay_invoice(fake_bolt11)
    assert recovered_preimage_hex == preimage.hex()
    assert hashlib.sha256(bytes.fromhex(recovered_preimage_hex)).hexdigest() == payment_hash


@pytest.mark.asyncio
async def test_demo_payment_client_bad_invoice():
    from client.lnd import DemoPaymentClient

    client = DemoPaymentClient()
    with pytest.raises(ValueError, match="Not a demo invoice"):
        await client.pay_invoice("lnbc100n1realinvoice...")
