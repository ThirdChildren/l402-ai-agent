"""Protected API endpoints gated by L402 micropayments."""

import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request, Response

from server.l402 import create_macaroon, verify_l402_token

router = APIRouter()

ENDPOINT_PRICES: dict[str, int] = {
    "/api/btc/price": 1,
    "/api/btc/fees": 2,
    "/api/report/summary": 10,
}


def _get_root_key(request: Request) -> bytes:
    return request.app.state.root_key


def _get_lnd(request: Request):
    return request.app.state.lnd


async def _require_l402(
    request: Request,
    response: Response,
    sats: int,
) -> bool:
    """
    Check Authorization header for valid L402 token.

    On missing/invalid token: sets 402 response with WWW-Authenticate challenge.
    Returns True if authorized, False otherwise (caller must return immediately).
    """
    root_key = _get_root_key(request)
    auth = request.headers.get("Authorization", "")

    if auth and verify_l402_token(auth, root_key):
        return True

    lnd = _get_lnd(request)
    bolt11, payment_hash = await lnd.create_invoice(sats, memo=str(request.url.path))
    macaroon_b64 = create_macaroon(payment_hash, root_key)

    response.status_code = 402
    response.headers["WWW-Authenticate"] = (
        f'L402 macaroon="{macaroon_b64}", invoice="{bolt11}"'
    )
    return False


@router.get("/api/btc/price")
async def btc_price(request: Request, response: Response) -> Any:
    """Return current BTC/USD price. Costs 1 sat."""
    if not await _require_l402(request, response, sats=1):
        return {"detail": "Payment required"}

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": "bitcoin", "vs_currencies": "usd"},
            )
            resp.raise_for_status()
            data = resp.json()
            price_usd = data["bitcoin"]["usd"]
    except Exception:
        price_usd = None

    return {
        "btc_usd": price_usd,
        "timestamp": int(time.time()),
        "source": "coingecko",
    }


@router.get("/api/btc/fees")
async def btc_fees(request: Request, response: Response) -> Any:
    """Return mempool fee estimates. Costs 2 sats."""
    if not await _require_l402(request, response, sats=2):
        return {"detail": "Payment required"}

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get("https://mempool.space/api/v1/fees/recommended")
            resp.raise_for_status()
            fees = resp.json()
    except Exception:
        fees = {
            "fastestFee": 20,
            "halfHourFee": 15,
            "hourFee": 10,
            "economyFee": 5,
            "minimumFee": 1,
        }

    return {"fees_sat_per_vbyte": fees, "timestamp": int(time.time())}


@router.get("/api/report/summary")
async def report_summary(request: Request, response: Response) -> Any:
    """Return a short market summary report. Costs 10 sats."""
    if not await _require_l402(request, response, sats=10):
        return {"detail": "Payment required"}

    return {
        "report": (
            "Bitcoin remains the dominant store-of-value asset in the digital economy. "
            "Layer-2 solutions like the Lightning Network continue to grow, enabling "
            "instant micropayments at near-zero cost. On-chain fees fluctuate with "
            "network demand; consolidating UTXOs during low-fee periods is advisable. "
            "Long-term holders (HODLers) continue to accumulate while short-term "
            "traders react to macro events."
        ),
        "generated_at": int(time.time()),
    }
