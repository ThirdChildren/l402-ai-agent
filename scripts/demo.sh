#!/usr/bin/env bash
# Waits for the server to be healthy, then runs a demo agent query.
# Prints a colored banner so the demo output is immediately recognisable.

set -euo pipefail

SERVER_URL="${L402_SERVER_URL:-http://server:8000}"

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║   ⚡ L402 AI Agent — Lightning-Native API Payments   ║"
echo "║   Portfolio demo by Nicola Sorbetto                  ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""
echo "Waiting for server at $SERVER_URL..."

until python -c "import httpx; httpx.get('$SERVER_URL/health').raise_for_status()" 2>/dev/null; do
  sleep 1
done

echo "Server ready. Launching agent..."
echo ""

python -m agent.agent \
  "Fetch the current BTC price and on-chain fee estimates, \
   then give me a one-paragraph market summary."
