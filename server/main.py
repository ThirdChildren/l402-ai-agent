"""FastAPI application entry point for the L402 paywall server."""

import binascii
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from server.l402 import generate_root_key
from server.lnd import DemoInvoiceClient, LNDInvoiceClient
from server.routes import router


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Initialise root key and LND client on startup."""
    root_key_hex = os.getenv("L402_ROOT_KEY", "")
    if root_key_hex and len(root_key_hex) == 64:
        application.state.root_key = binascii.unhexlify(root_key_hex)
    else:
        application.state.root_key = generate_root_key()

    demo_mode = os.getenv("DEMO_MODE", "false").lower() == "true"

    if demo_mode:
        print("[DEMO MODE — no real sats spent]")
        application.state.lnd = DemoInvoiceClient()
    else:
        application.state.lnd = LNDInvoiceClient(
            host=os.environ["SERVER_LND_HOST"],
            macaroon_hex=os.environ["SERVER_LND_MACAROON_HEX"],
            tls_cert_path=os.getenv("SERVER_LND_TLS_CERT_PATH"),
        )
    yield


app = FastAPI(title="L402 API Server", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint used by Docker and demo.sh."""
    return {"status": "ok"}


app.include_router(router)
