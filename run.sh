#!/usr/bin/env bash
# One-command dev launcher for the scalable stack:
# Postgres + Redis (Docker) → Celery worker → FastAPI → Next.js
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "▲ Aragon Support Intelligence — starting full stack"

# 1) infra: Postgres (pgvector) + Redis
echo "→ bringing up Postgres + Redis (docker compose)…"
docker compose -f "$ROOT/docker-compose.yml" up -d
# wait for Postgres to be healthy
until [ "$(docker inspect -f '{{.State.Health.Status}}' aragon-db 2>/dev/null)" = "healthy" ]; do sleep 2; done

# 2) backend env
cd "$ROOT/backend"
[ -d .venv ] || uv venv .venv
source .venv/bin/activate
uv pip install -q -r requirements.txt
set -a; [ -f .env ] && source .env; set +a

# 3) Celery worker (threads pool → one shared rate-limiter per process)
echo "→ starting Celery worker…"
celery -A app.celery_app worker --pool=threads --concurrency=6 --loglevel=warning &
WORKER=$!

# 4) FastAPI
echo "→ starting FastAPI…"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload &
BACK=$!

# 5) frontend
cd "$ROOT/frontend"
[ -d node_modules ] || npm install
npm run dev &
FRONT=$!

trap "kill $WORKER $BACK $FRONT 2>/dev/null; docker compose -f '$ROOT/docker-compose.yml' stop" EXIT
echo ""
echo "→ Dashboard:  http://localhost:3000"
echo "→ API docs:   http://localhost:8000/docs"
echo "→ Postgres:   localhost:5434   Redis: localhost:6381"
echo "(Ctrl-C stops the app and the containers)"
wait
