# Architecture (Scalable Stack)

![System architecture](architecture.png)

---

## Components

| Layer | Tech | Role | Scales by |
|-------|------|------|-----------|
| **Frontend** | Next.js + Tailwind + Recharts | 4 dashboards + chat | static/CDN |
| **API** | FastAPI (stateless) | parse, query, dispatch jobs, chat | run N copies behind a load balancer |
| **Workers** | Celery | durable AI jobs (enrich, index) | add worker processes/machines |
| **Queue** | Redis | task broker + job progress | managed Redis / cluster |
| **Database** | Postgres 16 | all relational data, indexed | bigger instance / read replicas |
| **Vector search** | pgvector (HNSW) | embeddings + cosine ANN | lives in Postgres; ANN stays fast |
| **LLM** | OpenAI-compatible adapter w/ failover | chat + enrichment (Groq), embeddings (Ollama) | swap/queue providers via env |

**Backend modules:** `db.py` (pooled Postgres + pgvector), `ingest.py` (streaming parse),
`analytics.py` / `insights.py` (SQL aggregates), `enrich.py` (per-conversation AI logic),
`vectorstore.py` (pgvector store + search), `chat.py` (hybrid RAG), `llm.py` (failover +
rate limiter), `celery_app.py` + `tasks.py` (jobs), `progress.py` (Redis job state).

---

## The four things you asked about

### 1. Postgres instead of SQLite
All data now lives in Postgres via a **connection pool** (`db.py`). A pool hands out a
bounded set of reusable connections, so hundreds of concurrent API requests and worker
threads don't each open their own — essential under load. Queries use real SQL features
(`percentile_cont` for medians, `FILTER` for state counts, `to_timestamp` for daily
buckets). Postgres also gives concurrent writers, transactions, and read replicas later.

### 2. pgvector for vector search (not FAISS)
You were right: FAISS is in-memory, so it doesn't persist or share across processes.
**pgvector** stores each conversation's embedding in a native `vector(768)` column with an
**HNSW index**, and search is a SQL query using the cosine operator `<=>`:
```sql
SELECT conversation_id, 1 - (embedding <=> :q) AS score
FROM conversation_vectors ORDER BY embedding <=> :q LIMIT 6;
```
The vectors live *with* the data (durable, shared by all workers/API copies), and HNSW
keeps nearest-neighbour search fast as the corpus grows.

### 3. Celery + Redis (durable, multi-worker)
Enrichment and indexing are no longer in-process threads. The API **enqueues one Celery
task per conversation** onto **Redis**; **worker processes** pull and run them. This means:
- **Durable** — `task_acks_late` + Redis AOF: if a worker crashes mid-task, the task is
  re-delivered, not lost.
- **Multi-worker** — run more workers (or more machines) and throughput scales linearly.
- **Retries** — a failing task retries with backoff; only after that is it counted failed.
- **Progress** — each task updates counters in Redis (`progress.py`), which the
  `/enrich/status` endpoint reads — so progress is correct even across many workers.

### 4. Streaming parse — what it is
A normal parser (`json.load`) reads the **entire file into memory** before you can touch
it — a 2 GB export needs ~2 GB+ of RAM and can crash the process. A **streaming parser**
(`ijson`) walks the file **incrementally**, handing you **one conversation at a time** and
discarding it before reading the next. Memory stays **flat and tiny** regardless of file
size, so ingestion scales to arbitrarily large exports. In code:
```python
for conv in ijson.items(file, "item"):   # yields array elements one by one
    ingest_one(conv)                      # process, then it's freed
```

### Bonus: automatic model failover (no paid endpoint)
Free tiers rate-limit **per model** (requests/min, tokens/min, tokens/**day**). We keep a
**chain** of models per role. When the active model returns **429**, `llm.py` transparently
switches to the next model and remembers it (so a drained model isn't retried every call).
A **token-aware rate limiter** also paces requests to stay under per-minute ceilings.
Configured purely via env:
```
LLM_MODEL=meta-llama/llama-4-scout-17b-16e-instruct      # enrichment primary
LLM_MODEL_FALLBACKS=openai/gpt-oss-120b,llama-3.1-8b-instant
CHAT_MODEL=openai/gpt-oss-120b                            # chat primary
CHAT_MODEL_FALLBACKS=llama-3.3-70b-versatile,llama-3.1-8b-instant
```
So a full enrichment run survives free-tier limits by spreading load across models'
separate daily buckets — and never hard-fails on a single 429.

---

## The three flows
- **① Upload (no AI):** stream-parse → upsert by id into Postgres → exact SQL analytics.
- **② Enrich (AI, durable):** dispatch Celery tasks → workers call LLM (cached, with
  failover) → write enrichment + entities → Insights.
- **③ Chat (AI):** embed question → pgvector HNSW search → retrieved conversations + exact
  stats → chat model writes a cited answer (stats-only fallback if embeddings are down).
