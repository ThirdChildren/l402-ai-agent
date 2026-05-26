"""L402-aware HTTP client. Automatically pays invoices on HTTP 402 responses."""

import re
from typing import Optional, Union

import httpx

from client.lnd import DemoPaymentClient, LNDPaymentClient
from client.token_cache import TokenCache


class L402Client:
    """
    HTTP client that handles the full L402 flow transparently.

    On first request to a protected endpoint:
      1. Sends request (with cached token if available)
      2. On 402: parses WWW-Authenticate, pays invoice, builds token
      3. Caches token, retries request with Authorization header
      4. Returns final response

    Usable standalone — no agent dependency.
    """

    def __init__(
        self,
        lnd: Union[LNDPaymentClient, DemoPaymentClient],
        cache: Optional[TokenCache] = None,
    ) -> None:
        self._lnd = lnd
        self._cache = cache or TokenCache()

    async def get(self, url: str, **kwargs) -> httpx.Response:
        """
        GET url, handling L402 payment automatically.

        Logs payment details (url, amount not directly available here —
        logged in the calling layer via spending_log).
        """
        cached_auth = self._cache.get(url)
        headers = dict(kwargs.pop("headers", {}))
        if cached_auth:
            headers["Authorization"] = cached_auth

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers=headers, **kwargs)

            if resp.status_code != 402:
                return resp

            www_auth = resp.headers.get("WWW-Authenticate", "")
            macaroon, invoice = self._parse_challenge(www_auth)
            preimage = await self._lnd.pay_invoice(invoice)
            auth_header = self._build_auth_header(macaroon, preimage)
            self._cache.set(url, auth_header)

            headers["Authorization"] = auth_header
            resp = await client.get(url, headers=headers, **kwargs)
            return resp

    def _parse_challenge(self, www_authenticate: str) -> tuple[str, str]:
        """Extract macaroon and invoice from WWW-Authenticate header."""
        macaroon_match = re.search(r'macaroon="([^"]+)"', www_authenticate)
        invoice_match = re.search(r'invoice="([^"]+)"', www_authenticate)
        if not macaroon_match or not invoice_match:
            raise ValueError(f"Malformed WWW-Authenticate: {www_authenticate!r}")
        return macaroon_match.group(1), invoice_match.group(1)

    def _build_auth_header(self, macaroon: str, preimage: str) -> str:
        """Build 'L402 <macaroon>:<preimage>' Authorization header."""
        return f"L402 {macaroon}:{preimage}"
