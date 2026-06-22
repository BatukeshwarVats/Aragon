# Run & Test Locally

## Prerequisites (one-time)
- **Docker Desktop** (for Postgres + Redis), **Node 18+**, **Python 3.11+**, **uv**
- **`backend/.env`** filled in (already set up: Groq key for chat/enrichment + ngrok URL for embeddings)
- **On the M4** (only needed for **Chat** + **Build index**, which use embeddings):
  ```bash
  ollama serve                 # with nomic-embed-text pulled
  ngrok http 11434             # copy the https URL → EMBED_BASE_URL in backend/.env
  ```
  (Enrichment/Insights uses Groq, so it does NOT need the M4. Only embeddings do.)

---

## Option A — one command (recommended)
```bash
cd /Users/batukeshwar/Assignment/Argon
./run.sh
```
This starts: Postgres+Redis (Docker) → Celery worker → FastAPI → Next.js.
Open **http://localhost:3000**. Ctrl-C stops the app and the containers.

---

## Option B — manual (4 terminals, good for seeing logs)

**1) Infrastructure**
```bash
cd /Users/batukeshwar/Assignment/Argon
docker compose up -d              # Postgres :5434, Redis :6381
docker ps                         # both should say "healthy"
```

**2) Celery worker** (does the AI background jobs)
```bash
cd backend && source .venv/bin/activate
set -a; source .env; set +a
celery -A app.celery_app worker --pool=threads --concurrency=4 --loglevel=info
```

**3) Backend API**
```bash
cd backend && source .venv/bin/activate
set -a; source .env; set +a
uvicorn app.main:app --reload --port 8000
```

**4) Frontend**
```bash
cd frontend && npm run dev        # http://localhost:3000
```

---

## Test it end-to-end
1. **Open** http://localhost:3000 → **Overview** shows totals, volume, reply-time, CSAT (instant, no AI).
2. **Agent Performance** → per-agent speed/resolution/CSAT + comparison table.
3. **Upload** → click **Upload JSON**, pick a file (try `docs/sample-conversation.json`).
   - `✓ Added N new` = new data; `Already loaded` = those conversations are already in (dedup).
4. **Insights → Run enrichment** → watch the progress bar (Celery workers processing). When done:
   issues, products, features, sentiment, solution quality, feature requests, at-risk customers.
5. **Chat → Build index**, then ask: *"How many refund requests and what causes them?"* → cited answer.

### Quick API smoke test (no browser)
```bash
curl localhost:8000/api/health
curl localhost:8000/api/overview
curl localhost:8000/api/llm/status          # is the LLM reachable?
curl -X POST localhost:8000/api/enrich       # start enrichment
curl localhost:8000/api/enrich/status        # poll until running:false
curl -X POST localhost:8000/api/chat -H 'Content-Type: application/json' \
     -d '{"question":"What are the top issues?"}'
```

---

## Infra sanity checks
```bash
docker ps                                                   # aragon-db + aragon-redis healthy
PGPASSWORD=aragon psql -h localhost -p 5434 -U aragon -d aragon -c '\dt'   # tables exist
redis-cli -p 6381 ping                                      # PONG
```

---

## Troubleshooting
- **Page shows "Server Error / Cannot find module './755.js'"** → the `.next` cache is corrupted.
  Fix: `cd frontend && rm -rf .next && npm run dev`.
  **Never run `npm run build` while `npm run dev` is running** — they share `.next` and collide.
- **Upload button / clicks do nothing** → almost always the corrupted-`.next` error above; clear it
  and **hard-refresh the browser (Cmd+Shift+R)**.
- **Chat fails or "retrieval unavailable"** → the M4 Ollama/ngrok (embeddings) is down or the ngrok
  URL changed. Restart `ollama serve` + `ngrok http 11434`, update `EMBED_BASE_URL` in `backend/.env`,
  restart the backend. (Enrichment/Insights still work without it.)
- **Enrichment stalls / many failures** → Groq free-tier daily token limit hit. The failover chain
  routes around it, but if all models are drained for the day, wait for reset or point `LLM_MODEL`
  at local Ollama (`RATE_LIMIT_RPM=0`).
- **Ports busy (5434/6381)** → another service is using them; change the mappings in
  `docker-compose.yml` and the URLs in `backend/.env`.
