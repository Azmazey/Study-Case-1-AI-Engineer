"""Integrasi penuh: run_agent -> LangGraph -> sql_query (DB sungguhan) + rag_search (indeks sungguhan).
Hanya LLM dan embedding yang dipalsukan (lihat tests/fakes.py). Butuh PostgreSQL + DATABASE_URL_RO.
Jalankan: pytest tests/test_integration.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

pytest.importorskip("agent.graph", reason="agent/ (Anggota C) belum ada di branch ini")
pytest.importorskip("rag.retriever", reason="rag/ (Anggota A) belum ada di branch ini")

from dashboard import trace  # noqa: E402
from tests import fakes  # noqa: E402

try:
    from sql.text2sql import execute_select
    execute_select("SELECT 1")
    DB_OK = True
except Exception:  # noqa: BLE001
    DB_OK = False

import agent.nodes as _nodes  # noqa: E402

pytestmark = [
    pytest.mark.skipif(not DB_OK, reason="PostgreSQL / DATABASE_URL_RO belum tersedia"),
    pytest.mark.skipif(not hasattr(_nodes, "get_llm"),
                       reason="fakes.py butuh agent.nodes.get_llm (agent C versi baru); agent saat ini memakai call_llm"),
]


@pytest.fixture
def ask(monkeypatch):
    import agent.graph as graph
    fakes.install(monkeypatch)
    trace.instrument()

    def _ask(sid, text):
        t = trace.start()
        answer = graph.run_agent(sid, text)
        return answer, trace.summarize(t)

    return _ask


def test_sql_penerimaan_oktober_sesuai_dataset(ask):
    answer, info = ask("int-sql-0001", "Berapa penerimaan uang yang masuk pada Oktober 2026?")
    assert "Rp545.000" in answer and info["kind"] == "sql"
    assert info["tables"][0]["rows"][0]["total_penerimaan"] == 545000


def test_lanjutan_periode_kas_memakai_memory(ask):
    sid = "int-mem-0001"
    ask(sid, "Berapa penerimaan uang yang masuk pada Oktober 2026?")
    answer, info = ask(sid, "Kalau berdasarkan periode kas Oktober?")
    assert "Rp540.000" in answer and "periode_kas" in info["sql"][0]


def test_sql_anggota_aktif(ask):
    answer, info = ask("int-sql-0002", "Berapa jumlah anggota aktif?")
    assert info["tables"][0]["rows"][0]["anggota_aktif"] == 28


def test_rag_nyata_menyebut_file_dan_halaman(ask):
    answer, info = ask("int-rag-0001", "Berapa TAK yang didapat dari perlombaan Belmawa?")
    assert info["kind"] == "rag" and info["sources"], answer
    assert "TELU-013" in info["sources"][0]["file"] and isinstance(info["sources"][0]["page"], int)
    assert "hlm." in answer


def test_rag_di_luar_dokumen_tidak_dikarang(ask):
    answer, info = ask("int-nf-00001", "Apa SOP peminjaman GPU Big Data Lab?")
    assert "belum tersedia" in answer and info["not_found"] and not info["sources"]


def test_gabungan_rag_sql_dalam_satu_jawaban(ask):
    answer, info = ask("int-both-001", "Ringkas kunjungan Bima Adinata pada Oktober 2026 dan jelaskan ketentuan penggunaan AI")
    assert info["kind"] == "rag+sql"
    assert info["tables"][0]["rows"][0]["jumlah_kunjungan"] == 1
    assert float(info["tables"][0]["rows"][0]["total_detik"]) == 3 * 3600
    assert info["sources"] and "TELU-010" in info["sources"][0]["file"]


def test_klarifikasi_nama_ambigu(ask):
    answer, info = ask("int-clar-0001", "Berapa kunjungan anggota ambigu?")
    assert "Anggota yang mana" in answer and info["clarification"]
