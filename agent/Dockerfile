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

CMD ["bash", "demo.sh"]
