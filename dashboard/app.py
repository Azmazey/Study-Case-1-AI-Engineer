"""dashboard/app.py  (Anggota B)

Backend FastAPI untuk antarmuka "Big Data Lab" (pixel art, React).
Memanggil run_agent(user_id, text) milik Anggota C secara langsung (interface tim).

Jalankan dari ROOT repo:
    uvicorn dashboard.app:app --reload --port 8000

Endpoint:
    GET  /api/health                   status agent & database
    POST /api/chat                     {session_id, message} -> jawaban + sumber + tabel
    GET  /api/summary                  kartu ringkasan & data grafik
    GET  /api/export/ringkasan.csv     ekspor ringkasan bulanan (fitur opsional)
Frontend hasil build (dashboard/frontend/dist) disajikan di "/".
"""
from __future__ import annotations

import csv
import io
import logging
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.concurrency import run_in_threadpool  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from dashboard import trace  # noqa: E402

log = logging.getLogger("dashboard")

# 1) bungkus rag_search / sql_query agar pemakaian tool tercatat, 2) baru import agent.
trace.instrument()

if os.getenv("DEMO_MODE", "0").strip() == "1":
    from dashboard.stub import run_agent  # type: ignore

    AGENT_MODE = "demo"
else:
    try:
        from agent.graph import run_agent  # type: ignore

        AGENT_MODE = "real"
    except Exception as e:  # noqa: BLE001
        log.warning("agent.graph belum tersedia (%s); memakai stub.", e)
        from dashboard.stub import run_agent  # type: ignore

        AGENT_MODE = "stub"

from sql.text2sql import execute_select  # noqa: E402

app = FastAPI(title="Telkom University & Big Data Assistant", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # Vite dev server
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ----------------------------------------------------------------------------
# Chat
# ----------------------------------------------------------------------------

_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_DOC_ID_RE = re.compile(r"^([A-Z]+(?:-[A-Z]+)?-\d{3})")
_SOURCE_BLOCK_RE = re.compile(r"\n+\**Sumber:?\**[ \t]*\n(?:[ \t]*[-•*][^\n]*\n?)+\s*$", re.I)


class ChatIn(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=1000)


def _source_view(src: dict) -> dict:
    fname = src.get("file") or ""
    m = _DOC_ID_RE.match(fname)
    return {"file": fname, "doc_id": m.group(1) if m else fname[:14], "page": src.get("page")}


@app.post("/api/chat")
async def chat(body: ChatIn):
    if not _SESSION_RE.match(body.session_id):
        raise HTTPException(422, "session_id tidak valid")
    text = body.message.strip()
    if not text:
        raise HTTPException(422, "Pesan kosong")

    def work() -> tuple[str, dict]:
        t = trace.start()
        try:
            answer = run_agent(body.session_id, text)
        except Exception as e:  # noqa: BLE001  run_agent seharusnya tidak melempar error
            log.exception("run_agent gagal")
            return f"Maaf, terjadi kesalahan pada agent: {str(e)[:150]}", {"kind": "error"}
        return (answer if isinstance(answer, str) else str(answer)), trace.summarize(t)

    started = time.perf_counter()
    answer, info = await run_in_threadpool(work)
    sources = [_source_view(s) for s in info.get("sources", [])]
    if sources:  # sumber ditampilkan sebagai lencana, jadi blok "Sumber:" di teks dibuang
        answer = _SOURCE_BLOCK_RE.sub("", answer).rstrip()
    return {
        "answer": answer,
        "kind": info.get("kind", "none"),
        "sources": sources,
        "tables": info.get("tables", []),
        "sql": info.get("sql", []),
        "not_found": info.get("not_found", False),
        "clarification": info.get("clarification", False),
        "elapsed": round(time.perf_counter() - started, 1),
    }


# ----------------------------------------------------------------------------
# Ringkasan (kartu + grafik)
# ----------------------------------------------------------------------------

_cache: dict[str, tuple[float, dict]] = {}


def _load_summary() -> dict:
    hit = _cache.get("summary")
    if hit and time.time() - hit[0] < 60:
        return hit[1]

    cards = execute_select(
        """
        SELECT
          (SELECT COUNT(*) FROM anggota WHERE status_anggota = 'aktif')              AS anggota_aktif,
          (SELECT COUNT(*) FROM kunjungan_lab)                                        AS total_kunjungan,
          (SELECT COUNT(DISTINCT anggota_id) FROM kunjungan_lab)                      AS pengunjung_unik,
          (SELECT COALESCE(SUM(nominal_bayar), 0) FROM pembayaran_kas
             WHERE status_pembayaran = 'diterima')                                    AS total_kas,
          (SELECT COUNT(*) FROM pembayaran_kas WHERE status_pembayaran = 'diterima')  AS transaksi_diterima,
          (SELECT MAX(check_in_at)::date FROM kunjungan_lab)                          AS data_hingga
        """
    )[0]
    visits = execute_select(
        "SELECT to_char(date_trunc('month', check_in_at), 'YYYY-MM') AS bulan, COUNT(*) AS nilai "
        "FROM kunjungan_lab GROUP BY 1 ORDER BY 1"
    )
    kas = execute_select(
        "SELECT to_char(date_trunc('month', dibayar_pada), 'YYYY-MM') AS bulan, SUM(nominal_bayar) AS nilai "
        "FROM pembayaran_kas WHERE status_pembayaran = 'diterima' GROUP BY 1 ORDER BY 1"
    )
    purpose = execute_select(
        "SELECT tujuan AS label, COUNT(*) AS nilai FROM kunjungan_lab GROUP BY 1 ORDER BY 2 DESC"
    )
    data = {
        "cards": cards,
        "visits_per_month": visits,
        "kas_per_month": kas,
        "visits_per_purpose": purpose,
    }
    _cache["summary"] = (time.time(), data)
    return data


@app.get("/api/summary")
async def summary():
    try:
        return await run_in_threadpool(_load_summary)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": f"Gagal memuat ringkasan dari database: {str(e)[:160]}"}, status_code=503)


@app.get("/api/export/ringkasan.csv")
async def export_csv():
    try:
        data = await run_in_threadpool(_load_summary)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)[:160]}, status_code=503)
    months = sorted({r["bulan"] for r in data["visits_per_month"]} | {r["bulan"] for r in data["kas_per_month"]})
    v = {r["bulan"]: r["nilai"] for r in data["visits_per_month"]}
    k = {r["bulan"]: r["nilai"] for r in data["kas_per_month"]}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["bulan", "jumlah_kunjungan", "penerimaan_kas_rp (waktu transaksi, status diterima)"])
    for m in months:
        w.writerow([m, v.get(m, 0), k.get(m, 0)])
    return Response(
        buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ringkasan_bigdata_lab.csv"'},
    )


@app.get("/api/health")
async def health():
    def probe() -> bool:
        try:
            execute_select("SELECT 1 AS ok")
            return True
        except Exception:  # noqa: BLE001
            return False

    db_ok = False if AGENT_MODE == "demo" else await run_in_threadpool(probe)
    return {"status": "ok", "agent": AGENT_MODE, "database": db_ok}


# ----------------------------------------------------------------------------
# Frontend (hasil build React)
# ----------------------------------------------------------------------------

DIST = Path(__file__).resolve().parent / "frontend" / "dist"

if DIST.exists():
    if (DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST in f.parents:
            return FileResponse(f)
        if "." in path.rsplit("/", 1)[-1]:  # file statis yang tidak ada (mis. logo-bdl.png)
            raise HTTPException(404)
        return FileResponse(DIST / "index.html")
else:

    @app.get("/", include_in_schema=False)
    async def no_frontend():
        return JSONResponse({
            "message": "Frontend belum di-build. Jalankan: cd dashboard/frontend && npm install && npm run build "
                       "(atau pakai mode dev: npm run dev).",
            "api_docs": "/docs",
        })
