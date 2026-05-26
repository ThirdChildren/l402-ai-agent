"""Tool definitions and handlers for the L402 AI agent."""

import json
import os
from typing import Any

from client.l402_client import L402Client
from client.lnd import DemoPaymentClient, LNDPaymentClient
from client.token_cache import TokenCache
from agent.spending_log import SpendingLog

TOOLS: list[dict[str, Any]] = [
    {
        "name": "call_paid_api",
        "description": (
            "Call an HTTP API endpoint that may require a Lightning Network micropayment. "
            "Handles L402 payment automatically: if the server responds with 402 Payment Required, "
            "pays the Lightning invoice in sats and retries. "
            "Use this tool to access premium data endpoints."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Full URL of the API endpoint to call.",
                },
                "description": {
                    "type": "string",
                    "description": "Brief description of why you are calling this endpoint.",
                },
            },
            "required": ["url"],
        },
    }
]


def _build_lnd_payment_client() -> DemoPaymentClient | LNDPaymentClient:
    demo_mode = os.getenv("DEMO_MODE", "false").lower() == "true"
    if demo_mode:
        return DemoPaymentClient()
    return LNDPaymentClient(
        host=os.environ["CLIENT_LND_HOST"],
        macaroon_hex=os.environ["CLIENT_LND_MACAROON_HEX"],
        tls_cert_path=os.getenv("CLIENT_LND_TLS_CERT_PATH"),
    )


async def handle_call_paid_api(
    url: str,
    description: str = "",
    l402_client: L402Client | None = None,
    spending_log: SpendingLog | None = None,
) -> str:
    """
    Execute a call_paid_api tool invocation.

    Pays automatically on 402. Logs payment to spending_log if provided.
    Returns JSON-serialized response body on success, error string on failure.
    """
    if l402_client is None:
        lnd = _build_lnd_payment_client()
        l402_client = L402Client(lnd=lnd, cache=TokenCache())

    print(f"\n  → Calling: {url}")
    if description:
        print(f"    Reason: {description}")

    try:
        import httpx as _httpx

        # Intercept 402 to log payment details before delegating to L402Client
        async with _httpx.AsyncClient(timeout=15.0) as probe:
            probe_resp = await probe.get(url)

        if probe_resp.status_code == 402:
            www_auth = probe_resp.headers.get("WWW-Authenticate", "")
            import re, hashlib

            invoice_match = re.search(r'invoice="([^"]+)"', www_auth)
            invoice = invoice_match.group(1) if invoice_match else ""

            # Extract sats from demo invoice (lnbcrt{N}n1demo_...)
            sats_match = re.search(r"lnbcrt(\d+)n", invoice)
            sats = int(sats_match.group(1)) if sats_match else 0

            # Extract payment hash from macaroon b64 identifier
            mac_match = re.search(r'macaroon="([^"]+)"', www_auth)
            payment_hash = ""
            if mac_match:
                try:
                    import base64
                    import pymacaroons as pymacaroon

                    serialized = base64.b64decode(mac_match.group(1)).decode()
                    m = pymacaroon.Macaroon.deserialize(serialized)
                    payment_hash = m.identifier
                except Exception:
                    payment_hash = "unknown"

            print(f"  ⚡ 402 received — paying {sats} sat(s)...")
            if spending_log:
                spending_log.record(url, sats, payment_hash)

        resp = await l402_client.get(url)

        if resp.status_code == 200:
            print(f"  ✓ {resp.status_code} OK")
            try:
                return json.dumps(resp.json(), indent=2)
            except Exception:
                return resp.text
        else:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

    except Exception as exc:
        return f"Error calling {url}: {exc}"
