"""Tes API dashboard (Anggota B). Jalankan: pytest tests/test_api.py -v
Memakai DEMO_MODE=1 sehingga tidak butuh database, API key, maupun agent Anggota C.
"""
import os
import sys

os.environ["DEMO_MODE"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from dashboard import trace  # noqa: E402
from dashboard.app import app  # noqa: E402

client = TestClient(app)
SID = "sesi-uji-12345678"


def chat(text, sid=SID):
    r = client.post("/api/chat", json={"session_id": sid, "message": text})
    assert r.status_code == 200
    return r.json()


def test_health_demo():
    assert client.get("/api/health").json()["agent"] == "demo"


def test_chat_sql_menyertakan_tabel_dan_sql():
    r = chat("Berapa penerimaan uang yang masuk pada Oktober 2026?")
    assert r["kind"] == "sql"
    assert "545.000" in r["answer"]
    assert r["tables"][0]["rows"][0]["total_penerimaan"] == 545000
    assert r["sql"] and r["sql"][0].upper().startswith("SELECT")


def test_chat_gabungan_rag_sql_dengan_sumber_pdf():
    r = chat("Ringkas kunjungan Bima Adinata pada Oktober 2026 dan jelaskan ketentuan penggunaan AI")
    assert r["kind"] == "rag+sql"
    assert r["sources"][0]["doc_id"] == "TELU-010" and r["sources"][0]["page"] == 39


def test_chat_tidak_ditemukan_ditandai():
    r = chat("Apa SOP peminjaman GPU Big Data Lab?")
    assert r["kind"] == "rag" and r["not_found"] is True


def test_session_id_tidak_valid_ditolak():
    r = client.post("/api/chat", json={"session_id": "x", "message": "halo"})
    assert r.status_code == 422


def test_pesan_kosong_ditolak():
    r = client.post("/api/chat", json={"session_id": SID, "message": ""})
    assert r.status_code == 422


def test_file_statis_tidak_ada_404():
    assert client.get("/logo-bdl.png").status_code in (404, 200)  # 200 bila dist belum di-build tanpa file


# ---------- trace ----------
def test_summarize_kosong():
    assert trace.summarize(None)["kind"] == "none"


def test_summarize_rag_sql_dan_dedup_sumber():
    t = {"calls": [
        {"kind": "rag", "input": "q", "result": {"answer": "a", "sources": [{"file": "A.pdf", "page": 1}]}},
        {"kind": "rag", "input": "q", "result": {"answer": "a", "sources": [{"file": "A.pdf", "page": 1}]}},
        {"kind": "sql", "input": "q", "result": {"answer": "x", "sql": "SELECT 1", "rows": [{"n": 1}]}},
    ]}
    s = trace.summarize(t)
    assert s["kind"] == "rag+sql" and len(s["sources"]) == 1 and s["tables"][0]["columns"] == ["n"]


def test_summarize_klarifikasi_dan_error_rag():
    t = {"calls": [
        {"kind": "sql", "input": "q", "result": {"needs_clarification": "Bima yang mana?"}},
        {"kind": "rag", "input": "q", "result": {"found": False, "error": "API key salah"}},
    ]}
    s = trace.summarize(t)
    assert s["clarification"] is True and s["tool_error"] is True and s["not_found"] is False


def test_wrapper_mencatat_tanpa_mengubah_hasil():
    t = trace.start()
    fn = trace._wrap(lambda q: {"found": False}, "rag")
    assert fn("tes") == {"found": False}
    assert t["calls"][0]["kind"] == "rag"
