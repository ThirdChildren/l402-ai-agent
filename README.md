# L402 AI Agent — Lightning-Native API Payments

An AI agent that autonomously discovers, pays for, and consumes APIs protected by the **L402 protocol** (HTTP 402 + Lightning Network micropayments). No human intervention required for payments.

---

## What is L402?

L402 repurposes HTTP 402 "Payment Required" using two cryptographic primitives: **macaroons** (bearer tokens whose identifier embeds a `payment_hash`) and **BOLT11 Lightning invoices** (which reveal a `preimage` when paid, where `sha256(preimage) == payment_hash`). A client that has paid presents `L402 <macaroon>:<preimage>` — the server verifies it stateless-ly using only a root key, with no database or Lightning node query per request.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        AI Agent (Claude)                        │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  call_paid_api tool  →  L402Client  →  DemoPaymentClient│   │
│  └─────────────────────────────────────────────────────────┘   │
└────────────────────────────────┬────────────────────────────────┘
                                 │ HTTP
                    ┌────────────▼────────────┐
                    │    FastAPI L402 Server   │
                    │  /api/btc/price  (1 sat) │
                    │  /api/btc/fees   (2 sat) │
                    │  /api/report/summary (10)│
                    └─────────────────────────┘

L402 Flow:
  GET /api/... ──────────────────────────────► Server
                ◄──── 402 + WWW-Authenticate ─
                        macaroon + invoice
  pay_invoice(bolt11) → preimage
  GET /api/... + "L402 <macaroon>:<preimage>" ► Server
                ◄──── 200 OK + data ──────────
```

---

## Quick Start (Demo — no Lightning node needed)

```bash
git clone <repo-url>
cd l402-ai-agent

cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=sk-ant-...

make demo
```

The demo simulates Lightning payments locally (`DEMO_MODE=true`). All L402 cryptographic checks run correctly — no real sats are spent. A banner confirms demo mode is active.

### Local development (without Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Terminal 1 — start server
DEMO_MODE=true uvicorn server.main:app --port 8000

# Terminal 2 — run agent
DEMO_MODE=true L402_SERVER_URL=http://localhost:8000 \
  python -m agent.agent "What is the current BTC price and recommended fee?"
```

---

## Commands

| Command | Description |
|---------|-------------|
| `make demo` | Full demo stack (Docker, demo mode, no LND) |
| `make demo-detach` | Same but detached; server at `http://localhost:8000` |
| `make demo-lnd` | Real Lightning payments in regtest (needs LND) |
| `make init-lnd` | Init LND wallets + fund + open channel |
| `make build` | Build Docker images only |
| `make logs` | Tail docker compose logs |
| `make clean` | Stop containers, remove volumes |
| `make test` | Run pytest suite |
| `make test-cov` | Run pytest with coverage report |
| `make lint` | ruff check + format check |
| `make fix` | ruff auto-fix + format |

---

## Real LND Setup (Regtest)

```bash
# Start full stack including two LND nodes + bitcoind
make demo-lnd

# In another terminal, once containers are up:
make init-lnd
# Follow output to copy macaroon hex values into .env

# Set in .env:
# DEMO_MODE=false
# SERVER_LND_HOST=http://localhost:8080
# SERVER_LND_MACAROON_HEX=<from init-lnd output>
# CLIENT_LND_HOST=http://localhost:8081
# CLIENT_LND_MACAROON_HEX=<from init-lnd output>
```

Pointing at a production LND node: set `SERVER_LND_HOST` and `CLIENT_LND_HOST` to your node's REST endpoint, add TLS cert path if needed, and set `DEMO_MODE=false`.

---

## Protected Endpoints

| Endpoint | Cost | Returns |
|----------|------|---------|
| `GET /api/btc/price` | 1 sat | BTC/USD price (CoinGecko) |
| `GET /api/btc/fees` | 2 sats | Mempool fee estimates (sat/vbyte) |
| `GET /api/report/summary` | 10 sats | Short market summary report |
| `GET /health` | free | `{"status": "ok"}` |

---

## Example Agent Output

```
╔══════════════════════════════════════════════════════╗
║   ⚡ L402 AI Agent — Lightning-Native API Payments   ║
║   Portfolio demo by Nicola Sorbetto                  ║
╚══════════════════════════════════════════════════════╝

Server ready. Launching agent...

User: Fetch the current BTC price and on-chain fee estimates, then give me a one-paragraph market summary.

[Tool: call_paid_api]

  → Calling: http://server:8000/api/btc/price
    Reason: Fetch current BTC price
  ⚡ 402 received — paying 1 sat(s)...
  ✓ 200 OK

[Tool: call_paid_api]

  → Calling: http://server:8000/api/btc/fees
    Reason: Fetch on-chain fee estimates
  ⚡ 402 received — paying 2 sat(s)...
  ✓ 200 OK

── Spending Log ──────────────────────────────────────
  14:32:01     1 sat  http://server:8000/api/btc/price  [a3f9c1d82e4b7f01...]
  14:32:02     2 sat  http://server:8000/api/btc/fees   [b7c2e4f19a3d8c02...]
  Total: 3 sats
──────────────────────────────────────────────────────

Agent:

Bitcoin is currently trading at $X,XXX USD. On-chain fees are moderate: fastest
confirmation costs ~20 sat/vbyte, while economy transactions settle within an
hour at ~5 sat/vbyte. The Lightning Network continues to mature as a payment
layer, with L402 enabling seamless micropayment-gated APIs — as demonstrated
by this very query, which autonomously paid 3 sats to fetch this data.
```

---

## Project Structure

```
l402-ai-agent/
├── server/          FastAPI paywall (macaroon issuance, LND invoice creation)
│   ├── l402.py      Macaroon create/verify, L402 token verification
│   ├── lnd.py       LND REST client + DemoInvoiceClient
│   ├── routes.py    Protected endpoints (/api/btc/price, /fees, /report)
│   └── main.py      FastAPI app entry point + lifespan
├── client/          Reusable L402-aware HTTP client
│   ├── l402_client.py  Auto-pays on 402, caches tokens
│   ├── lnd.py       LND payment client + DemoPaymentClient
│   └── token_cache.py  In-memory + file-based token cache
├── agent/           Claude-powered agent
│   ├── agent.py     Tool-use loop, system prompt, entry point
│   ├── tools.py     call_paid_api tool definition + handler
│   └── spending_log.py  Per-session payment tracker
├── tests/           pytest suite (21 tests, 0 warnings)
├── scripts/
│   ├── demo.sh      Wait-for-server + launch agent
│   └── init-lnd.sh  LND wallet init + channel open
├── docker-compose.yml      Demo stack (no LND)
├── docker-compose.lnd.yml  LND overlay (regtest)
└── Makefile
```

---

## What This Demonstrates

1. **L402 protocol** — correct macaroon issuance, preimage verification (`sha256(preimage) == payment_hash`), stateless server-side auth
2. **LND integration** — REST API calls for invoice creation (`/v1/invoices`) and payment (`/v1/channels/transactions`)
3. **Agentic patterns** — Claude `tool_use` loop, message history management, autonomous multi-step execution
4. **Production thinking** — demo mode, token caching (surviving restarts), per-session spending log, env-based config
5. **Code clarity** — `server/l402.py` is ~60 lines; readable top-to-bottom in 5 minutes

---

## Environment Variables

See `.env.example` for full documentation. Required for demo mode:

```dotenv
ANTHROPIC_API_KEY=sk-ant-...
DEMO_MODE=true
```
