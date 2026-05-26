"""LND REST client for invoice creation (server side)."""

import hashlib
import os
import secrets
from typing import Optional

import httpx


class LNDInvoiceClient:
    """Wraps LND REST API for creating and checking invoices."""

    def __init__(
        self,
        host: str,
        macaroon_hex: str,
        tls_cert_path: Optional[str] = None,
    ) -> None:
        self.host = host.rstrip("/")
        self.headers = {"Grpc-Metadata-Macaroon": macaroon_hex}
        self.tls_cert_path = tls_cert_path

    def _client(self) -> httpx.AsyncClient:
        verify: str | bool = self.tls_cert_path if self.tls_cert_path else False
        return httpx.AsyncClient(headers=self.headers, verify=verify, timeout=10.0)

    async def create_invoice(self, value_sats: int, memo: str = "") -> tuple[str, str]:
        """
        Create a Lightning invoice via LND REST.

        Returns (bolt11_invoice, payment_hash_hex).
        """
        async with self._client() as client:
            resp = await client.post(
                f"{self.host}/v1/invoices",
                json={"value": str(value_sats), "memo": memo},
            )
            resp.raise_for_status()
            data = resp.json()
            payment_hash_hex = data["r_hash"]
            if isinstance(payment_hash_hex, list):
                payment_hash_hex = bytes(payment_hash_hex).hex()
            bolt11 = data["payment_request"]
            return bolt11, payment_hash_hex

    async def check_invoice(self, payment_hash_hex: str) -> bool:
        """Return True if the invoice has been settled."""
        async with self._client() as client:
            resp = await client.get(
                f"{self.host}/v1/invoice/{payment_hash_hex}",
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("settled", False)


class DemoInvoiceClient:
    """
    Simulates LND for demo mode.

    Generates a fake invoice where preimage is derivable from payment_hash,
    allowing the client to 'pay' without a real Lightning node.
    All L402 cryptographic checks still run correctly.
    """

    async def create_invoice(self, value_sats: int, memo: str = "") -> tuple[str, str]:
        """
        Generate a demo invoice.

        preimage = random 32 bytes
        payment_hash = sha256(preimage)
        bolt11 = fake string embedding the payment_hash
        """
        preimage = secrets.token_bytes(32)
        payment_hash = hashlib.sha256(preimage).hexdigest()
        # Embed preimage in fake bolt11 so demo client can extract it
        bolt11 = f"lnbcrt{value_sats}n1demo_{preimage.hex()}"
        return bolt11, payment_hash

    async def check_invoice(self, payment_hash_hex: str) -> bool:
        """Demo always reports settled."""
        return True
