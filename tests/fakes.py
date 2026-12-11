"""Pengganti LLM dan embedding untuk menguji integrasi TANPA internet dan TANPA API key.

Yang dipalsukan hanya model bahasa dan embedding. Yang nyata: database PostgreSQL, validator SELECT,
indeks RAG (546 chunk), BM25, LangGraph, memory, dan pencatat trace dashboard.
"""
from __future__ import annotations

import json
import re

import numpy as np
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda


class FakeLLM:
    """Meniru ChatOpenAI.invoke(messages) -> AIMessage; perilaku ditentukan fungsi script(messages)."""

    def __init__(self, script):
        self.script = script
        self.calls: list[list] = []

    def invoke(self, messages, *a, **k):
        self.calls.append(messages)
        return AIMessage(content=self.script(messages))


def agent_script(messages) -> str:
    """Skrip LLM agent: rewrite / router / compose, dikenali dari system prompt-nya."""
    system, human = str(messages[0].content), str(messages[-1].content)
    if system.startswith("Tugasmu menulis ulang"):
        question = human.split("Pertanyaan Terbaru User:")[-1].strip()
        if "periode kas" in question.lower():
            return "Berapa total penerimaan kas Oktober 2026 berdasarkan periode_kas?"
        return question
    if system.startswith("Klasifikasikan"):
        from agent.nodes import heuristic_route
        return heuristic_route(human)
    if "SATU jawaban ringkas" in human:  # compose gabungan
        sql = human.split("Hasil SQL:\n")[1].split("\nBaris data:")[0]
        rag = human.split("Hasil dokumen (RAG):\n")[1]
        return f"Data lab: {sql}\n\nDokumen: {rag}"
    return "Halo! Aku siap membantu."  # obrolan


def sql_ask(system: str, user: str, max_tokens: int = 600) -> str:
    """Pengganti sql.text2sql._ask: SQL dibuat dari aturan sederhana, lalu dijalankan di DB sungguhan."""
    if system.startswith("Kamu adalah ahli PostgreSQL"):
        q = user.split("Pertanyaan:")[1].split("\n")[0].lower()
        if "pengunjung unik" in q:
            sql = ("SELECT (SELECT COUNT(*) FROM anggota WHERE status_anggota = 'aktif') AS anggota_aktif, "
                   "(SELECT COUNT(*) FROM kunjungan_lab) AS total_kunjungan, "
                   "(SELECT COUNT(DISTINCT anggota_id) FROM kunjungan_lab) AS pengunjung_unik")
        elif "keseluruhan" in q:
            sql = ("SELECT SUM(nominal_bayar) AS total_penerimaan, COUNT(*) AS transaksi_diterima "
                   "FROM pembayaran_kas WHERE status_pembayaran = 'diterima'")
        elif "bima" in q:
            sql = ("SELECT COUNT(*) AS jumlah_kunjungan, "
                   "COALESCE(SUM(EXTRACT(EPOCH FROM (k.check_out_at - k.check_in_at))), 0) AS total_detik "
                   "FROM kunjungan_lab k JOIN anggota a ON a.anggota_id = k.anggota_id "
                   "WHERE a.kode_anggota = 'BDL-2026-028' AND k.check_out_at IS NOT NULL "
                   "AND k.check_in_at >= '2026-10-01' AND k.check_in_at < '2026-11-01'")
        elif "periode_kas" in q or "periode kas" in q:
            sql = ("SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas "
                   "WHERE status_pembayaran = 'diterima' AND periode_kas >= DATE '2026-10-01' "
                   "AND periode_kas < DATE '2026-11-01'")
        elif "penerimaan" in q or "uang" in q:
            sql = ("SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas "
                   "WHERE status_pembayaran = 'diterima' AND dibayar_pada >= '2026-10-01' "
                   "AND dibayar_pada < '2026-11-01'")
        elif "aktif" in q:
            sql = "SELECT COUNT(*) AS anggota_aktif FROM anggota WHERE status_anggota = 'aktif'"
        elif "ambigu" in q:
            return json.dumps({"sql": None, "clarification": "Anggota yang mana? Sebutkan nama lengkap atau kode BDL-nya.", "unanswerable": None})
        else:
            return json.dumps({"sql": None, "clarification": None, "unanswerable": "Data itu tidak tersedia di database."})
        return json.dumps({"sql": sql, "clarification": None, "unanswerable": None})
    rows = json.loads(user.split("Hasil (JSON):")[1].strip())  # langkah menyusun jawaban
    return "Hasil: " + "; ".join(
        f"{k} = " + (f"Rp{int(v):,}".replace(",", ".") if "total_penerimaan" in k
                     else f"{int(v) // 3600} jam" if k == "total_detik" else str(v))
        for k, v in rows[0].items()
    )


class FakeEmbeddings:
    """Vektor query = vektor chunk dengan skor BM25 tertinggi (meniru pencarian makna yang tepat)."""

    def embed_query(self, text: str):
        from rag import retriever

        idx = retriever._index
        scores = idx.bm25.get_scores(retriever.tokenize(text))
        best = int(np.argmax(scores)) if scores.max() > 0 else 0
        return [float(x) for x in idx.store.store[idx.chunks[best]["id"]]["vector"]]

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]


def fake_rag_model():
    """Pengganti model chat RAG: menolak pertanyaan GPU, selain itu merangkum blok [1]."""
    def run(prompt_value):
        text = prompt_value.to_string()
        question = text.split("PERTANYAAN:")[-1].strip()
        if "gpu" in question.lower():
            return AIMessage(content="TIDAK_DITEMUKAN")
        context = text.split("KONTEKS:\n", 1)[-1]  # abaikan system prompt yang juga memuat "[1]"
        block = re.search(r"\[1\][^\n]*\n(?:Keterangan dokumen:[^\n]*\n)?(.{0,160})", context, re.S)
        snippet = re.sub(r"\s+", " ", block.group(1)).strip() if block else "isi dokumen"
        return AIMessage(content=f"Menurut dokumen: {snippet} [1]")
    return RunnableLambda(run)


def install(monkeypatch):
    """Pasang semua pengganti. Mengembalikan FakeLLM agent supaya tes bisa memeriksa pemanggilannya."""
    import agent.nodes as nodes
    import agent.graph as graph
    import rag.config as rag_config
    import rag.retriever as retriever
    import sql.text2sql as t2s

    llm = FakeLLM(agent_script)
    monkeypatch.setattr(nodes, "get_llm", lambda *a, **k: llm)
    monkeypatch.setattr(t2s, "_ask", sql_ask)
    monkeypatch.setattr(rag_config, "SUMOPOD_API_KEY", "test-key")
    monkeypatch.setattr(rag_config, "make_embeddings", lambda: FakeEmbeddings())
    monkeypatch.setattr(rag_config, "make_chat_model", fake_rag_model)
    monkeypatch.setattr(retriever, "_index", None)
    monkeypatch.setattr(retriever, "_chain", None)
    monkeypatch.setattr(graph, "_graph", None)
    for _k in ("MEMORY_DATABASE_URL", "DATABASE_URL", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.delenv(_k, raising=False)
    return llm
