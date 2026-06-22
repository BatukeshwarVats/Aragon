# Aragon Support Intelligence

A scalable tool that ingests Intercom support-conversation JSON exports and turns them into:

1. **Support performance analytics** — agent speed, resolution, satisfaction, reopen rates.
2. **Org & product insights** — products, issues, feature requests, sentiment (LLM-extracted).
3. **Chat with data** — a RAG chatbot over the conversations, with cited sources.

## Docs
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — components, how it works (ELI5), scalability, diagram
- **[docs/TESTING.md](docs/TESTING.md)** — data structure, making test files, end-to-end test steps

## Stack (scalable)
- **Frontend:** Next.js 14 (App Router) + Tailwind + Recharts
- **API:** FastAPI (stateless)
- **Database:** Postgres 16 + **pgvector** (relational data + vector search in one place)
- **Jobs:** **Celery + Redis** — durable, multi-worker enrichment & indexing
- **Ingestion:** **streaming parse** (`ijson`) — constant memory on huge files
- **LLM:** OpenAI-compatible adapter with **automatic model failover** on 429
  (Groq for chat/enrichment, local Ollama for embeddings)

## Prerequisites
- Docker (for Postgres + Redis), Node 18+, Python 3.11+, `uv`
- An LLM endpoint: a Groq free key (chat/enrichment) + Ollama for embeddings
  (local or via ngrok). See `backend/.env.example`.

## Run (one command)
```bash
cp backend/.env.example backend/.env   # fill in your keys/URLs
./run.sh
```
This starts Postgres + Redis (Docker), a Celery worker, FastAPI, and Next.js.
- Dashboard → http://localhost:3000
- API docs → http://localhost:8000/docs

### Or run the pieces manually
```bash
# infra
docker compose up -d                       # Postgres :5434, Redis :6381

# backend
cd backend && uv venv .venv && source .venv/bin/activate
uv pip install -r requirements.txt
set -a; source .env; set +a
celery -A app.celery_app worker --pool=threads --concurrency=6 --loglevel=info &
uvicorn app.main:app --reload --port 8000 &

# frontend
cd frontend && npm install && npm run dev
```

## Using it
1. **Upload JSON** on the Overview tab — analytics populate instantly (exact, no AI).
2. **Insights tab → Run enrichment** — Celery workers analyze conversations (with progress).
3. **Chat tab → Build index**, then ask questions — grounded, cited answers.
4. **Clear data** (Overview) wipes everything for a clean demo.

## LLM configuration (failover)
Models are configured as **chains**; on a 429 the adapter falls over to the next model:
```env
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_...
LLM_MODEL=meta-llama/llama-4-scout-17b-16e-instruct      # enrichment primary
LLM_MODEL_FALLBACKS=openai/gpt-oss-120b,llama-3.1-8b-instant
CHAT_MODEL=openai/gpt-oss-120b                           # chat primary
CHAT_MODEL_FALLBACKS=llama-3.3-70b-versatile,llama-3.1-8b-instant
EMBED_BASE_URL=https://xxxx.ngrok-free.dev/v1            # Ollama (Groq has no embeddings)
EMBED_API_KEY=ollama
EMBED_MODEL=nomic-embed-text
```

## Status
- [x] Postgres + pgvector
- [x] Celery + Redis durable multi-worker jobs
- [x] Streaming ingestion
- [x] Automatic LLM model failover + token rate limiting
- [x] All three modules + polished UI

## Layout
```
docker-compose.yml          Postgres (pgvector) + Redis
backend/app/
  db.py schema.sql          Postgres pool + schema
  ingest.py                 streaming parse + upsert
  analytics.py insights.py  SQL aggregates
  enrich.py                 per-conversation AI logic
  vectorstore.py            pgvector store + search
  chat.py                   hybrid RAG
  llm.py rate_limit.py      provider adapter + failover + limiter
  celery_app.py tasks.py    durable jobs
  progress.py               Redis job progress
  main.py                   FastAPI
frontend/app/               Overview · Agents · Insights · Chat
docs/                       ARCHITECTURE.md · TESTING.md · architecture.png
```
