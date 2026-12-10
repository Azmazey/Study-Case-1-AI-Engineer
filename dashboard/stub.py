"""dashboard/stub.py  (Anggota B)

Pengganti run_agent() selama agent.graph (Anggota C) belum di-merge.
Format sama dengan interface tim: run_agent(user_id, text) -> str.

- Mode biasa  : router kata kunci sederhana yang memanggil sql_query()/rag_search() ASLI
                bila tersedia. Ini BUKAN agent LangGraph, hanya agar UI bisa dicoba.
- DEMO_MODE=1 : jawaban contoh tanpa database dan tanpa API key (angka dari brief
                Study Case 1). Hanya untuk mengembangkan/menunjukkan tampilan.
"""
from __future__ import annotations

import os
import re

from dashboard import trace

DEMO = os.getenv("DEMO_MODE", "0").strip() == "1"
_last_topic: dict[str, str] = {}  # user_id -> topik terakhir (memory sederhana untuk demo)

_SQL_WORDS = re.compile(r"kunjungan|kas|anggota|penerimaan|uang masuk|durasi|pengunjung|check-?in", re.I)


def _demo(user_id: str, text: str) -> str:
    low = text.lower()
    if "periode kas" in low or (low.startswith("kalau") and "periode" in low):
        rows = [{"periode": "Oktober 2026", "dasar": "periode_kas", "total_penerimaan": 540000}]
        trace.record("sql", text, {
            "answer": "", "rows": rows,
            "sql": "SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas "
                   "WHERE status_pembayaran = 'diterima' AND periode_kas = '2026-10-01'",
        })
        return ("Tetap membahas **Oktober 2026**, tetapi memakai *periode_kas*: "
                "penerimaan kas yang diterima sebesar **Rp540.000**.")
    if "sop" in low and "gpu" in low:
        trace.record("rag", text, {"found": False})
        return ("SOP peminjaman GPU Big Data Lab belum tersedia pada dokumen yang diberikan, "
                "jadi aku tidak bisa menjelaskan prosedurnya tanpa mengarang.")
    if "bima" in low and "ai" in low:
        rows = [{"nama": "Bima Adinata", "bulan": "Oktober 2026", "kunjungan": 1, "total_durasi": "3 jam"}]
        trace.record("sql", text, {"answer": "", "rows": rows, "sql": "SELECT ... FROM kunjungan_lab ..."})
        trace.record("rag", text, {"answer": "", "sources": [
            {"file": "TELU-010-Panduan-Penggunaan-AI-untuk-Pembelajaran-dan-Pengajaran-v1-0.pdf", "page": 39}]})
        return ("**Bima Adinata (Oktober 2026):** 1 kunjungan, total 3 jam.\n\n"
                "Menurut panduan penggunaan AI [TELU-010 hlm. 39], bila RPS belum mengatur, mahasiswa "
                "perlu mengonfirmasi dan memperoleh persetujuan dosen terlebih dahulu.")
    if "tak" in low or "belmawa" in low:
        trace.record("rag", text, {"answer": "", "sources": [
            {"file": "TELU-013-Pedoman-Transkrip-Aktivitas-Kemahasiswaan-TAK-2022.pdf", "page": 9}]})
        return "[CONTOH DEMO] Poin TAK perlombaan Belmawa dijelaskan di Pedoman TAK 2022 [TELU-013 hlm. 9]."
    if "ai" in low and "mahasiswa" in low:
        trace.record("rag", text, {"answer": "", "sources": [
            {"file": "TELU-010-Panduan-Penggunaan-AI-untuk-Pembelajaran-dan-Pengajaran-v1-0.pdf", "page": 39}]})
        return "[CONTOH DEMO] Mahasiswa perlu mengonfirmasi ketentuan AI dengan dosen pengampu [TELU-010 hlm. 39]."
    if "aktif" in low or "pengunjung unik" in low:
        rows = [{"anggota_aktif": 28, "total_kunjungan": 240, "pengunjung_unik": 28}]
        trace.record("sql", text, {"answer": "", "rows": rows, "sql": "SELECT ... FROM anggota, kunjungan_lab"})
        return "Ada **28 anggota aktif**, **240 kunjungan**, dan **28 pengunjung unik**."
    if "keseluruhan" in low or "2026" not in low and "kas" in low:
        rows = [{"total_penerimaan": 2255000, "transaksi_diterima": 101}]
        trace.record("sql", text, {"answer": "", "rows": rows, "sql": "SELECT SUM(nominal_bayar), COUNT(*) FROM pembayaran_kas WHERE status_pembayaran='diterima'"})
        return "Total penerimaan kas **Rp2.255.000** dari **101 transaksi** berstatus diterima (dibatalkan tidak dihitung)."
    if "penerimaan" in low or "uang" in low:
        rows = [{"bulan": "Oktober 2026", "dasar": "dibayar_pada", "total_penerimaan": 545000}]
        trace.record("sql", text, {"answer": "", "rows": rows,
                                   "sql": "SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas WHERE status_pembayaran = 'diterima' AND dibayar_pada >= '2026-10-01' AND dibayar_pada < '2026-11-01'"})
        return "Penerimaan uang pada **Oktober 2026** adalah **Rp545.000** (berdasarkan waktu transaksi, status diterima)."
    return "[CONTOH DEMO] Aku asisten Big Data Lab. Tanyakan panduan kampus atau data kunjungan dan kas lab."


def run_agent(user_id: str, text: str) -> str:
    if DEMO:
        return _demo(user_id, text)

    if _SQL_WORDS.search(text):
        try:
            from sql.text2sql import sql_query

            r = sql_query(text)
            return r.get("answer") or r.get("needs_clarification") or "Data tidak ditemukan."
        except Exception as e:  # noqa: BLE001
            return f"[STUB] Gagal memanggil sql_query: {str(e)[:120]}"
    try:
        from rag import rag_search

        r = rag_search(text)
        if r.get("answer"):
            return r["answer"]
        return r.get("error") or "Informasi itu tidak ditemukan pada dokumen yang tersedia."
    except Exception:  # noqa: BLE001
        return f"[STUB] Agent (Anggota C) belum tersambung. Pertanyaanmu: {text}"
