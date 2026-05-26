#!/usr/bin/env bash
# Initialise LND wallets, fund them, open a channel from client → server.
# Run AFTER: docker compose -f docker-compose.yml -f docker-compose.lnd.yml up -d
# Then: make init-lnd

set -euo pipefail

BITCOIND_RPC="http://user:pass@localhost:18443"
LND_SERVER="http://localhost:8080"
LND_CLIENT="http://localhost:8081"

wait_lnd() {
  local url="$1"
  local name="$2"
  echo "Waiting for $name..."
  until curl -sf --insecure "$url/v1/state" > /dev/null 2>&1; do sleep 2; done
  echo "$name ready."
}

bitcoin_cli() {
  curl -sf --user user:pass \
    -d "{\"jsonrpc\":\"1.0\",\"method\":\"$1\",\"params\":[$2]}" \
    "$BITCOIND_RPC" | python3 -c "import sys,json; print(json.load(sys.stdin)['result'])"
}

wait_lnd "$LND_SERVER" "lnd-server"
wait_lnd "$LND_CLIENT" "lnd-client"

echo "Creating wallets..."
# Create wallets (password: password)
curl -sf --insecure -X POST "$LND_SERVER/v1/initwallet" \
  -d '{"wallet_password":"cGFzc3dvcmQ=","aezeed_passphrase":""}' > /dev/null || true
curl -sf --insecure -X POST "$LND_CLIENT/v1/initwallet" \
  -d '{"wallet_password":"cGFzc3dvcmQ=","aezeed_passphrase":""}' > /dev/null || true

sleep 3

echo "Mining 101 blocks for coinbase maturity..."
ADDRESS=$(bitcoin_cli "getnewaddress" '"", "bech32"')
bitcoin_cli "generatetoaddress" "101, \"$ADDRESS\""

echo "Getting lnd-server address..."
SERVER_ADDR=$(curl -sf --insecure "$LND_SERVER/v1/newaddress?type=0" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['address'])")

echo "Funding lnd-client from bitcoind..."
CLIENT_ADDR=$(curl -sf --insecure "$LND_CLIENT/v1/newaddress?type=0" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['address'])")
bitcoin_cli "sendtoaddress" "\"$CLIENT_ADDR\", 1"
bitcoin_cli "generatetoaddress" "6, \"$ADDRESS\""

sleep 5

echo "Getting lnd-server node pubkey..."
SERVER_PUBKEY=$(curl -sf --insecure "$LND_SERVER/v1/getinfo" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['identity_pubkey'])")
SERVER_HOST="lnd-server:9735"

echo "Connecting client → server..."
curl -sf --insecure -X POST "$LND_CLIENT/v1/peers" \
  -d "{\"addr\":{\"pubkey\":\"$SERVER_PUBKEY\",\"host\":\"$SERVER_HOST\"},\"perm\":false}" > /dev/null || true

sleep 2

echo "Opening channel (500000 sats)..."
curl -sf --insecure -X POST "$LND_CLIENT/v1/channels" \
  -d "{\"node_pubkey_string\":\"$SERVER_PUBKEY\",\"local_funding_amount\":\"500000\",\"push_sat\":\"250000\"}" > /dev/null

bitcoin_cli "generatetoaddress" "6, \"$ADDRESS\""
sleep 5

echo ""
echo "Exporting admin macaroon hex values..."
echo "(Copy these into your .env as SERVER_LND_MACAROON_HEX / CLIENT_LND_MACAROON_HEX)"
echo ""

# These paths are inside the containers — run via docker exec
echo "SERVER_LND_MACAROON_HEX (run inside lnd-server container):"
echo "  docker exec lnd-server xxd -p -c 256 /root/.lnd/data/chain/bitcoin/regtest/admin.macaroon"
echo ""
echo "CLIENT_LND_MACAROON_HEX (run inside lnd-client container):"
echo "  docker exec lnd-client xxd -p -c 256 /root/.lnd/data/chain/bitcoin/regtest/admin.macaroon"
echo ""
echo "LND init complete."
