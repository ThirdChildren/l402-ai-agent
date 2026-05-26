# CLAUDE.md — L402 AI Agent with Lightning Network Payments

## Project Overview

Build a Python-based AI agent that can autonomously discover, pay for, and consume APIs protected by the **L402 protocol** (HTTP 402 + Lightning Network). The project consists of three components:

1. **L402 Server** — a FastAPI paywall that gates a premium data API behind Lightning micropayments
2. **L402 Client** — a reusable Python HTTP client that handles the full 402 → pay → retry flow automatically
3. **AI Agent** — a Claude-powered agent with a `call_paid_api` tool, capable of accessing L402-gated endpoints without any human intervention

This is a portfolio project demonstrating deep understanding of Lightning Network payment flows, cryptographic authentication (macaroons), and agentic AI patterns. Code quality, clear structure, and a working end-to-end demo are the top priorities.

---

## Repository Structure

```
l402-ai-agent/
├── CLAUDE.md                  ← this file
├── README.md                  ← setup instructions and demo walkthrough
├── .env.example               ← all required env vars documented
├── .env                       ← local overrides (git-ignored)
├── pyproject.toml             ← Python dependencies
├── Makefile                   ← developer shortcuts
├── docker-compose.yml         ← full stack: server + agent (demo mode)
├── docker-compose.lnd.yml     ← optional overlay: adds real LND nodes
│
├── server/
│   ├── Dockerfile
│   ├── __init__.py
│   ├── main.py                ← FastAPI app entry point
│   ├── l402.py                ← macaroon issuance + verification logic
│   ├── lnd.py                 ← LND REST client (invoice creation)
│   └── routes.py              ← protected API endpoints (demo data)
│
├── client/
│   ├── __init__.py
│   ├── l402_client.py         ← L402-aware HTTP client (auto-pay on 402)
│   ├── lnd.py                 ← LND REST client (invoice payment)
│   └── token_cache.py         ← in-memory + optional file-based token cache
│
├── agent/
│   ├── Dockerfile
│   ├── __init__.py
│   ├── agent.py               ← Claude agent with tool loop
│   ├── tools.py               ← tool definitions and handlers
│   └── spending_log.py        ← tracks sats spent per session
│
├── tests/
│   ├── test_server.py
│   ├── test_client.py
│   └── test_agent.py
│
└── scripts/
    ├── wait-for-it.sh         ← health-check helper (standard script)
    └── demo.sh                ← prints colored banner + runs agent demo query
```

---

## Tech Stack

| Layer            | Technology                            | Notes                                        |
| ---------------- | ------------------------------------- | -------------------------------------------- |
| Language         | Python 3.11+                          | Use type hints everywhere                    |
| Server framework | FastAPI                               | async, Pydantic v2 for models                |
| ASGI server      | Uvicorn                               | for local dev                                |
| HTTP client      | httpx                                 | async-capable, used in both client and agent |
| Macaroon library | pymacaroon                            | macaroon issuance and verification           |
| AI agent         | Anthropic SDK (`anthropic`)           | `claude-sonnet-4-6` model, tool_use loop     |
| Lightning node   | LND via REST API                      | also support NWC as fallback                 |
| Env management   | python-dotenv                         | load `.env` files                            |
| Testing          | pytest + pytest-asyncio               | unit + integration tests                     |
| Linting          | ruff                                  | fast linter + formatter                      |
| Containerisation | Docker + Compose                      | multi-stage builds, health checks            |
| Regtest LN nodes | `lncm/bitcoind` + `lightninglabs/lnd` | LND overlay for real payments                |

---

## Protocol Deep-Dive: How L402 Works

L402 repurposes HTTP 402 "Payment Required" by combining:

- **Macaroons**: cryptographic bearer tokens that embed a `payment_hash` in their identifier. They can include first-party caveats (e.g. `service = premium-data`, `expires_at = 2026-06-01`). Verification is stateless — only needs the root key.
- **BOLT11 Lightning invoices**: a `payment_hash` is embedded in the invoice. Paying it reveals the `preimage` where `sha256(preimage) == payment_hash`.

The token presented to the server is: `base64(macaroon) + ":" + hex(preimage)`

**The 4-step flow:**

```
Client                         Server                        Lightning
  |                               |                               |
  |── GET /api/resource ─────────>|                               |
  |                               |                               |
  |<── HTTP 402 ─────────────────-|                               |
  |    WWW-Authenticate: L402     |                               |
  |    macaroon="AgEL..."         |                               |
  |    invoice="lnbc10n1..."      |                               |
  |                               |                               |
  |── pay_invoice("lnbc...") ─────────────────────────────────-->|
  |<── preimage="abc123..." ──────────────────────────────────---|
  |                               |                               |
  |── GET /api/resource ─────────>|                               |
  |   Authorization: L402         |                               |
  |   <macaroon>:<preimage>       |                               |
  |                               |── verify: sha256(preimage)    |
  |                               |   == payment_hash in macaroon |
  |<── HTTP 200 OK ──────────────-|                               |
```

**Key property**: verification is **stateless**. The server never queries the Lightning node for each request — it only checks `sha256(preimage) == payment_hash`, which is pure cryptography.

---

## Implementation Spec

### `server/l402.py` — Macaroon Logic

```python
# Public interface to implement:

def generate_root_key() -> bytes:
    """Generate a 32-byte root key. In production: load from env, persist it."""

def create_macaroon(payment_hash: str, root_key: bytes, caveats: list[str] = []) -> str:
    """
    Create a macaroon with payment_hash as identifier.
    Add any passed caveats as first-party caveats.
    Return base64-encoded serialized macaroon.
    """

def verify_macaroon(macaroon_b64: str, root_key: bytes) -> str | None:
    """
    Verify macaroon signature against root_key.
    Return the payment_hash (macaroon identifier) if valid, else None.
    """

def verify_l402_token(auth_header: str, root_key: bytes) -> bool:
    """
    Parse 'L402 <macaroon_b64>:<preimage_hex>' from Authorization header.
    Verify: 1) macaroon signature, 2) sha256(preimage) == payment_hash.
    Return True if both checks pass.
    """
```

### `server/lnd.py` — Invoice Creation

```python
class LNDInvoiceClient:
    def __init__(self, host: str, macaroon_hex: str, tls_cert_path: str | None = None):
        ...

    async def create_invoice(self, value_sats: int, memo: str = "") -> tuple[str, str]:
        """
        Call POST /v1/invoices on LND REST.
        Return (bolt11_invoice, payment_hash_hex).
        """

    async def check_invoice(self, payment_hash_hex: str) -> bool:
        """Return True if the invoice has been settled."""
```

### `server/routes.py` — Protected Endpoints

Implement at minimum three endpoints to demonstrate different pricing:

| Endpoint                  | Price (sats) | Returns                                   |
| ------------------------- | ------------ | ----------------------------------------- |
| `GET /api/btc/price`      | 1 sat        | Current BTC price (fetch from public API) |
| `GET /api/btc/fees`       | 2 sats       | Mempool fee estimates                     |
| `GET /api/report/summary` | 10 sats      | A short generated text report             |

Each endpoint must:

1. Check `Authorization` header for a valid L402 token
2. If missing or invalid → return HTTP 402 with `WWW-Authenticate` header
3. If valid → return the data

The `WWW-Authenticate` header format must be exactly:

```
L402 macaroon="<base64>", invoice="<bolt11>"
```

### `client/l402_client.py` — Auto-paying HTTP Client

```python
class L402Client:
    def __init__(self, lnd: LNDPaymentClient, cache: TokenCache | None = None):
        ...

    async def get(self, url: str, **kwargs) -> httpx.Response:
        """
        1. Try GET with cached token if available
        2. On 402: parse challenge, pay invoice, build token, cache it
        3. Retry GET with Authorization header
        4. Return final response
        """

    def _parse_challenge(self, www_authenticate: str) -> tuple[str, str]:
        """Extract macaroon and invoice from WWW-Authenticate header."""

    def _build_auth_header(self, macaroon: str, preimage: str) -> str:
        """Return 'L402 <macaroon>:<preimage>'"""
```

### `client/token_cache.py`

Simple dict-based cache keyed on URL. Optionally persist to a JSON file so tokens survive process restarts (a token is valid until the server's macaroon root key changes).

### `agent/tools.py` — Tool Definitions

Define exactly **one tool** for the agent:

```python
TOOLS = [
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
                    "description": "Full URL of the API endpoint to call."
                },
                "description": {
                    "type": "string",
                    "description": "Brief description of why you are calling this endpoint."
                }
            },
            "required": ["url"]
        }
    }
]
```

### `agent/agent.py` — The Agent Loop

```python
async def run_agent(user_query: str, available_endpoints: list[str]) -> str:
    """
    Run a Claude agent that can autonomously call L402-gated APIs.

    - Inject available_endpoints into the system prompt
    - Run the standard tool_use loop until stop_reason == "end_turn"
    - Print each tool call and payment to stdout
    - Return the final text response
    """
```

System prompt must tell the agent:

- It has a Lightning wallet and can pay for API calls in sats
- List of available endpoints with their descriptions and prices
- It should fetch data, analyze it, and answer the user's question

---

## Configuration (`.env`)

```dotenv
# LND Node — Server (invoice creation)
SERVER_LND_HOST=https://localhost:8080
SERVER_LND_MACAROON_HEX=0201036c6e64...
SERVER_LND_TLS_CERT_PATH=/path/to/tls.cert   # optional, skip TLS verify if absent

# LND Node — Client (invoice payment)
CLIENT_LND_HOST=https://localhost:8080
CLIENT_LND_MACAROON_HEX=0201036c6e64...
CLIENT_LND_TLS_CERT_PATH=/path/to/tls.cert

# Server config
L402_ROOT_KEY=                    # 64 hex chars; auto-generated if blank (not persistent)
SERVER_HOST=0.0.0.0
SERVER_PORT=8000

# Anthropic
ANTHROPIC_API_KEY=sk-ant-...

# Optional: use NWC instead of LND for the client
NWC_CONNECTION_STRING=nostr+walletconnect://...
```

---

## Demo Mode (No Real Lightning Node)

Since reviewers may not have an LND node, implement a **demo/simulation mode** activated by `DEMO_MODE=true` in `.env`.

In demo mode:

- The server generates a real invoice structure but uses a fake `payment_hash`
- The client "pays" by deriving the preimage from the hash directly (skipping real LN payment)
- All L402 cryptographic verification still runs correctly
- A clear `[DEMO MODE — no real sats spent]` banner is printed

This lets the recruiter run the full end-to-end flow locally with `docker-compose up`.

---

## Docker Setup

### Design principles

- **One `Dockerfile` per runnable component** (`server/Dockerfile`, `agent/Dockerfile`). No monolithic image.
- **Multi-stage builds** to keep final images lean: `builder` stage installs deps, `runtime` stage copies only what's needed.
- **Demo mode** (`DEMO_MODE=true`) requires zero external services — the full stack runs with a single command.
- **LND overlay** (`docker-compose.lnd.yml`) adds real `lnd` + `bitcoind` containers for production-like testing without touching the base compose file.

---

### `server/Dockerfile`

```dockerfile
# --- builder ---
FROM python:3.11-slim AS builder
WORKDIR /app
COPY pyproject.toml .
RUN pip install --no-cache-dir uv && uv pip install --system .

# --- runtime ---
FROM python:3.11-slim AS runtime
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY server/ ./server/

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

HEALTHCHECK --interval=5s --timeout=3s --retries=10 \
  CMD python -c "import httpx; httpx.get('http://localhost:8000/health').raise_for_status()"

CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

The server must expose a `GET /health` endpoint that returns `{"status": "ok"}` — used by Docker health checks and the agent's startup wait logic.

---

### `agent/Dockerfile`

```dockerfile
FROM python:3.11-slim AS builder
WORKDIR /app
COPY pyproject.toml .
RUN pip install --no-cache-dir uv && uv pip install --system .

FROM python:3.11-slim AS runtime
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY client/ ./client/
COPY agent/ ./agent/
COPY scripts/demo.sh ./demo.sh

ENV PYTHONUNBUFFERED=1

# Waits for server to be healthy, then runs the demo query
CMD ["bash", "demo.sh"]
```

---

### `docker-compose.yml` — Demo stack (no LND required)

```yaml
# docker-compose.yml
# Run with: docker compose up
# Full demo with no Lightning node. DEMO_MODE simulates payments.

services:
  server:
    build:
      context: .
      dockerfile: server/Dockerfile
    env_file: .env
    environment:
      - DEMO_MODE=${DEMO_MODE:-true}
      - SERVER_HOST=0.0.0.0
      - SERVER_PORT=8000
    ports:
      - "8000:8000"
    healthcheck:
      test:
        [
          "CMD",
          "python",
          "-c",
          "import httpx; httpx.get('http://localhost:8000/health').raise_for_status()",
        ]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 5s

  agent:
    build:
      context: .
      dockerfile: agent/Dockerfile
    env_file: .env
    environment:
      - DEMO_MODE=${DEMO_MODE:-true}
      - L402_SERVER_URL=http://server:8000
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
    depends_on:
      server:
        condition: service_healthy
```

Note that `server` and `agent` share the same Docker network by default, so the agent reaches the server at `http://server:8000`. The `L402_SERVER_URL` env var must be read in `agent/agent.py` instead of hardcoding `localhost`.

---

### `docker-compose.lnd.yml` — LND overlay (real payments)

This file is a **Compose overlay**: `docker compose -f docker-compose.yml -f docker-compose.lnd.yml up`.
It adds two LND nodes (one for the server, one for the client) connected to a local `bitcoind` in `regtest` mode.

```yaml
# docker-compose.lnd.yml
# Overlay for real Lightning payments in regtest.
# Usage: docker compose -f docker-compose.yml -f docker-compose.lnd.yml up

services:
  bitcoind:
    image: lncm/bitcoind:v25.0
    command: >
      -regtest
      -rpcuser=user
      -rpcpassword=pass
      -zmqpubrawblock=tcp://0.0.0.0:28332
      -zmqpubrawtx=tcp://0.0.0.0:28333
      -fallbackfee=0.0002
    ports:
      - "18443:18443"
    volumes:
      - bitcoind_data:/data

  lnd-server:
    image: lightninglabs/lnd:v0.18.3-beta
    command: >
      --bitcoin.active
      --bitcoin.regtest
      --bitcoin.node=bitcoind
      --bitcoind.rpchost=bitcoind
      --bitcoind.rpcuser=user
      --bitcoind.rpcpass=pass
      --bitcoind.zmqpubrawblock=tcp://bitcoind:28332
      --bitcoind.zmqpubrawtx=tcp://bitcoind:28333
      --restlisten=0.0.0.0:8080
      --no-macaroons=false
      --accept-keysend
    depends_on: [bitcoind]
    ports:
      - "8080:8080"
    volumes:
      - lnd_server_data:/root/.lnd

  lnd-client:
    image: lightninglabs/lnd:v0.18.3-beta
    command: >
      --bitcoin.active
      --bitcoin.regtest
      --bitcoin.node=bitcoind
      --bitcoind.rpchost=bitcoind
      --bitcoind.rpcuser=user
      --bitcoind.rpcpass=pass
      --bitcoind.zmqpubrawblock=tcp://bitcoind:28332
      --bitcoind.zmqpubrawtx=tcp://bitcoind:28333
      --restlisten=0.0.0.0:8080
      --no-macaroons=false
    depends_on: [bitcoind]
    ports:
      - "8081:8080"
    volumes:
      - lnd_client_data:/root/.lnd

  server:
    environment:
      - DEMO_MODE=false
      - SERVER_LND_HOST=http://lnd-server:8080
    depends_on:
      lnd-server:
        condition: service_started

  agent:
    environment:
      - DEMO_MODE=false
      - CLIENT_LND_HOST=http://lnd-client:8080
    depends_on:
      lnd-client:
        condition: service_started

volumes:
  bitcoind_data:
  lnd_server_data:
  lnd_client_data:
```

> **Important**: When running with the LND overlay, a `scripts/init-lnd.sh` script must be provided that: creates wallets on both nodes, mines 101 blocks to activate regtest coinbase maturity, opens a channel from `lnd-client` to `lnd-server`, and exports the admin macaroon hex values into the environment. Claude Code must write this script.

---

### `Makefile`

```makefile
.PHONY: demo demo-lnd test lint build clean logs

# ── Demo (no LND node required) ──────────────────────────────────────────────
demo:
	@echo "⚡ Starting L402 AI Agent in DEMO MODE..."
	DEMO_MODE=true docker compose up --build

demo-detach:
	DEMO_MODE=true docker compose up --build -d
	@echo "Server: http://localhost:8000  |  Logs: make logs"

# ── Real Lightning (regtest) ──────────────────────────────────────────────────
demo-lnd:
	@echo "⚡ Starting with real LND nodes (regtest)..."
	docker compose -f docker-compose.yml -f docker-compose.lnd.yml up --build

init-lnd:
	@echo "🔧 Initialising LND wallets and opening channel..."
	bash scripts/init-lnd.sh

# ── Development ───────────────────────────────────────────────────────────────
build:
	docker compose build

logs:
	docker compose logs -f

clean:
	docker compose down -v --remove-orphans

# ── Testing & linting (run locally, not in Docker) ───────────────────────────
test:
	pytest tests/ -v

test-cov:
	pytest tests/ -v --cov=server --cov=client --cov=agent --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .

fix:
	ruff check --fix .
	ruff format .
```

---

### Environment variable resolution in containers

All containers load `.env` via `env_file: .env` in compose. Values set under `environment:` in the compose file **override** `.env` values — use this to inject container-internal hostnames (e.g. `L402_SERVER_URL=http://server:8000`) without touching the local `.env`.

The `.env.example` must document every variable with a one-line comment. Variables required only in LND mode should be clearly marked `# LND mode only`.

---

### `scripts/demo.sh`

```bash
#!/usr/bin/env bash
# Waits for the server to be healthy, then runs a demo agent query.
# Prints a colored banner so the demo output is immediately recognisable.

set -euo pipefail

SERVER_URL="${L402_SERVER_URL:-http://server:8000}"

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║   ⚡ L402 AI Agent — Lightning-Native API Payments   ║"
echo "║   Portfolio demo by [YOUR NAME]                      ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""
echo "Waiting for server at $SERVER_URL..."

until curl -sf "$SERVER_URL/health" > /dev/null; do
  sleep 1
done

echo "Server ready. Launching agent..."
echo ""

python -m agent.agent \
  "Fetch the current BTC price and on-chain fee estimates, \
   then give me a one-paragraph market summary."
```

---

## README.md Requirements

The README must include:

1. **What is L402** — 3-sentence explanation
2. **Architecture diagram** (ASCII art is fine)
3. **Quick start** — `git clone` → `cp .env.example .env` → `make demo` → see output
4. **Real LND setup** — how to point at a real node
5. **Example agent output** — a copy-paste of what the terminal looks like when the agent runs
6. **Portfolio notes** — what this project demonstrates technically

---

## Code Quality Requirements

- All public functions must have docstrings
- All function signatures must have type hints
- No `Any` types unless absolutely unavoidable
- Use `async/await` throughout (FastAPI + httpx async)
- Errors must be caught and re-raised with context (no silent failures)
- Log every L402 payment with: endpoint URL, amount in sats, payment hash (truncated)
- The `L402Client` must be usable standalone (no agent dependency)

---

## What This Project Must Demonstrate

For a recruiter or hiring manager at a Lightning company, this project must show:

1. **Protocol understanding** — correct implementation of the macaroon + preimage verification
2. **LND integration** — real REST API calls to create and pay invoices
3. **Agentic patterns** — clean tool_use loop, proper message history management
4. **Production thinking** — env config, demo mode, token caching, spending logs
5. **Code clarity** — someone should be able to read `l402.py` and understand L402 in 5 minutes

The agent running a query, paying 3 sats autonomously, and returning a coherent answer is the "wow moment" for the demo. Make that flow as clean and visible as possible in the terminal output.
