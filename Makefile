.PHONY: demo demo-detach demo-lnd init-lnd build logs clean test test-cov lint fix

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
