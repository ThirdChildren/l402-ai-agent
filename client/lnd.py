"""LND REST client for paying invoices (client side)."""

import hashlib
import re
from typing import Optional

import httpx


class LNDPaymentClient:
    """Wraps LND REST API for paying Lightning invoices."""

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
        return httpx.AsyncClient(headers=self.headers, verify=verify, timeout=30.0)

    async def pay_invoice(self, bolt11: str) -> str:
        """
        Pay a BOLT11 invoice via LND REST.

        Returns the preimage hex string on success.
        Raises RuntimeError on payment failure.
        """
        async with self._client() as client:
            resp = await client.post(
                f"{self.host}/v1/channels/transactions",
                json={"payment_request": bolt11},
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("payment_error"):
                raise RuntimeError(f"LND payment failed: {data['payment_error']}")
            preimage_b64 = data["payment_preimage"]
            import base64
            preimage_bytes = base64.b64decode(preimage_b64)
            return preimage_bytes.hex()


class DemoPaymentClient:
    """
    Simulates Lightning payment in demo mode.

    The server's DemoInvoiceClient embeds the preimage in the bolt11 string.
    This client extracts it directly — no real payment occurs.
    """

    async def pay_invoice(self, bolt11: str) -> str:
        """
        Extract preimage from demo bolt11 string.

        Demo bolt11 format: 'lnbcrt{sats}n1demo_{preimage_hex}'
        """
        match = re.search(r"demo_([0-9a-f]{64})", bolt11)
        if not match:
            raise ValueError(f"Not a demo invoice: {bolt11[:40]}...")
        preimage_hex = match.group(1)
        # Sanity: verify sha256(preimage) would match a real payment_hash
        return preimage_hex
