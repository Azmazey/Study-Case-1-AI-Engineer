"""Tes alur agent (LangGraph) tanpa LLM/DB: LLM dan tool diganti tiruan.
Jalankan: pytest tests/test_agent.py -v
"""
import os
import sys

for k in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "DATABASE_URL"):
    os.environ.pop(k, None)          # paksa InMemorySaver
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from agent import nodes  # noqa: E402
from agent.graph import run_agent  # noqa: E402


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    seen = {"rag": [], "sql": [], "rewrite_inputs": [], "split": []}

    def route_of(q):
        q = q.lower()
        s, r = "kas" in q or "kunjungan" in q, "ai" in q.split() or "ketentuan" in q
        return "both" if s and r else "sql" if s else "rag" if r else "chat"

    def structured(msgs, schema, temperature=0.0):
        q = str(msgs[-1].content)
        if schema is nodes.SplitQuery:
            seen["split"].append(q)
            return schema(sql_question="Berapa kunjungan Bima Oktober 2026?", rag_question="Bagaimana ketentuan AI jika RPS belum mengaturnya?")
        return schema(route=route_of(q))

    monkeypatch.setattr(nodes, "call_llm_structured", structured)

    def llm(msgs, temperature=0.0, max_tokens=0):
        text = str(msgs[-1].content)
        if "Pertanyaan Terbaru User" in text:
            seen["rewrite_inputs"].append(text)
            return "Berapa penerimaan kas berdasarkan periode kas Oktober 2026?"
        return "RINGKASAN: " + text[:60].replace("\n", " ")

    monkeypatch.setattr(nodes, "call_llm", llm)
    monkeypatch.setattr(nodes, "_call_rag", lambda q: seen["rag"].append(q) or {"answer": "Perlu persetujuan dosen [TELU-010 hlm. 39].", "sources": [{"file": "TELU-010.pdf", "page": 39}]})
    monkeypatch.setattr(nodes, "_call_sql", lambda q: seen["sql"].append(q) or {"answer": "Rp545.000", "sql": "SELECT 1", "rows": [{"x": 1}]})
    return seen


def test_route_sql_menjawab_tanpa_rag(fake):
    assert run_agent("u1", "Berapa kas Oktober?") == "Rp545.000"
    assert fake["sql"] and not fake["rag"]


def test_route_rag(fake):
    assert "hlm. 39" in run_agent("u2", "Apa ketentuan AI?")
    assert fake["rag"] and not fake["sql"]


def test_route_both_memanggil_dua_tool(fake):
    out = run_agent("u3", "kunjungan dan ketentuan AI")
    assert fake["rag"] and fake["sql"] and out.startswith("RINGKASAN")


def test_both_memecah_pertanyaan_untuk_masing_masing_tool(fake):
    run_agent("u3b", "kunjungan Bima dan ketentuan AI")
    assert fake["sql"][-1] == "Berapa kunjungan Bima Oktober 2026?"       # SQL tidak menerima bagian dokumen
    assert fake["rag"][-1] == "Bagaimana ketentuan AI jika RPS belum mengaturnya?"  # RAG tidak menerima bagian data lab


def test_both_gagal_memecah_memakai_pertanyaan_utuh(fake, monkeypatch):
    orig = nodes.call_llm_structured

    def broken(msgs, schema, temperature=0.0):
        if schema is nodes.SplitQuery:
            raise ValueError("bukan JSON")
        return orig(msgs, schema, temperature)

    monkeypatch.setattr(nodes, "call_llm_structured", broken)
    run_agent("u3c", "kunjungan dan ketentuan AI")
    assert fake["sql"][-1] == fake["rag"][-1] == "kunjungan dan ketentuan AI"


def test_permintaan_kirim_pdf_dijawab_jujur_tanpa_tool(fake):
    out = run_agent("u3d", "Kirim PDF panduan penggunaan AI yang tadi.")
    assert "belum tersedia" in out and "PDF" in out
    assert not fake["rag"] and not fake["sql"]


def test_chat_tanpa_tool(fake):
    run_agent("u4", "halo")
    assert not fake["rag"] and not fake["sql"]


def test_memory_pertanyaan_lanjutan_ditulis_ulang_dengan_riwayat(fake):
    run_agent("u5", "Berapa kas Oktober?")
    run_agent("u5", "Kalau berdasarkan periode kas?")
    assert fake["rewrite_inputs"] and "Berapa kas Oktober?" in fake["rewrite_inputs"][0]
    assert "periode kas Oktober 2026" in fake["sql"][-1]


def test_pertanyaan_mandiri_tidak_ditulis_ulang_dengan_riwayat(fake):
    """Bug nyata: setelah menanyakan Bima, 'penerimaan uang Oktober 2026' disisipi nama Bima oleh LLM."""
    run_agent("u5b", "Berapa kunjungan Bima Adinata pada Oktober 2026?")
    run_agent("u5b", "Berapa penerimaan kas yang masuk pada Oktober 2026?")
    assert not fake["rewrite_inputs"]                                   # LLM rewrite tidak dipanggil
    assert fake["sql"][-1] == "Berapa penerimaan kas yang masuk pada Oktober 2026?"


@pytest.mark.parametrize("lanjutan", ["Kalau berdasarkan periode kas Oktober?", "Bagaimana dengan November 2026?",
                                      "Berapa durasinya?", "Untuk Budi saja?", "Dan yang tadi?"])
def test_pertanyaan_lanjutan_tetap_ditulis_ulang(fake, lanjutan):
    run_agent("u5c" + lanjutan[:4], "Berapa kas Oktober 2026?")
    run_agent("u5c" + lanjutan[:4], lanjutan)
    assert fake["rewrite_inputs"]


def test_sesi_berbeda_tidak_berbagi_memory(fake):
    run_agent("a1", "Berapa kas Oktober?")
    run_agent("b1", "Kalau berdasarkan periode kas?")
    assert not fake["rewrite_inputs"]            # sesi b1 tidak punya riwayat -> tidak ada rewrite


def test_input_kosong_dan_error_tidak_melempar(monkeypatch):
    assert "pertanyaan" in run_agent("u6", "  ").lower()
    monkeypatch.setattr(nodes, "call_llm_structured", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert "kendala" in run_agent("u7", "apa saja")
