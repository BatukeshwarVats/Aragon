"""FastAPI app — scalable stack (Postgres + pgvector + Celery/Redis).

Endpoints keep the SAME response shapes as before, so the frontend is unchanged.
Long-running work (enrichment, indexing) is dispatched to Celery, not run inline.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import analytics, chat, insights, llm, progress, vectorstore
from . import ingest as ingest_mod
from . import tasks
from .db import init_db

app = FastAPI(title="Aragon Support Intelligence", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    results = []
    for f in files:
        if not f.filename.endswith(".json"):
            raise HTTPException(400, f"{f.filename} is not a .json file")
        # Stream the upload to a temp file so ingestion parses it without loading
        # the whole thing into memory.
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
            while chunk := await f.read(1 << 20):
                tmp.write(chunk)
            tmp_path = Path(tmp.name)
        try:
            results.append(ingest_mod.ingest_file(tmp_path))
        finally:
            tmp_path.unlink(missing_ok=True)
    return {"results": results, "overview": analytics.overview()}


@app.post("/api/reset")
def reset():
    if progress.status("enrich")["running"] or progress.status("index")["running"]:
        raise HTTPException(409, "A job is running; wait for it to finish before clearing.")
    removed = ingest_mod.clear_all()
    progress.clear("enrich")
    progress.clear("index")
    return {"status": "cleared", "removed": removed}


@app.get("/api/overview")
def overview():
    return analytics.overview()


@app.get("/api/agents")
def agents():
    return analytics.agent_leaderboard()


@app.get("/api/analytics/reply-times")
def reply_times():
    return analytics.reply_time_distribution()


@app.get("/api/analytics/volume")
def volume():
    return analytics.volume_by_day()


@app.get("/api/analytics/csat")
def csat():
    return analytics.csat_distribution()


# ── LLM + enrichment (Module 2) ─────────────────────────────────────

@app.get("/api/llm/status")
def llm_status():
    return llm.ping()


@app.post("/api/enrich")
def start_enrich():
    if progress.status("enrich")["running"]:
        return {"status": "already_running", **progress.status("enrich")}
    queued = tasks.start_enrichment()
    return {"status": "started", "queued": queued}


@app.get("/api/enrich/status")
def enrich_status():
    return progress.status("enrich")


@app.get("/api/insights")
def insights_overview():
    return insights.overview()


@app.get("/api/insights/feature-requests")
def insights_feature_requests():
    return insights.feature_requests()


@app.get("/api/insights/unhappy-customers")
def insights_unhappy():
    return insights.unhappy_customers()


# ── RAG chat (Module 3) ─────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str


@app.post("/api/chat/index")
def chat_index():
    if progress.status("index")["running"]:
        return {"status": "already_running", **progress.status("index")}
    queued = tasks.start_indexing()
    return {"status": "started", "queued": queued}


@app.get("/api/chat/index/status")
def chat_index_status():
    return {**progress.status("index"), "indexed": vectorstore.count()}


@app.post("/api/chat")
def chat_ask(req: ChatRequest):
    if not req.question.strip():
        raise HTTPException(400, "empty question")
    if vectorstore.count() == 0:
        raise HTTPException(409, "index_empty")
    return chat.ask(req.question)
