"""Konfigurasi RAG: environment (.env), katalog dokumen, parameter, dan klien Sumopod.

API key hanya dibaca dari environment / file .env di root repo (tidak pernah di-commit).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")  # variabel yang sudah di-set (mis. di server) tidak ditimpa


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, "").strip()
    return value or default


# --- Sumopod (API kompatibel OpenAI) ---
SUMOPOD_API_KEY = _env("SUMOPOD_API_KEY")
SUMOPOD_BASE_URL = _env("SUMOPOD_BASE_URL", "https://ai.sumopod.com/v1")
EMBED_MODEL = _env("SUMOPOD_EMBED_MODEL", "text-embedding-3-small")
# Model penyusun jawaban RAG. Bisa dibedakan dari model agent lewat RAG_CHAT_MODEL.
CHAT_MODEL = _env("RAG_CHAT_MODEL") or _env("SUMOPOD_CHAT_MODEL", "glm-5.3-flash")
MAX_ANSWER_TOKENS = int(_env("RAG_MAX_TOKENS", "1500"))

# --- Lokasi file ---
DOCS_DIR = Path(_env("RAG_DOCS_DIR", str(REPO_ROOT / "rag" / "docs")))
INDEX_DIR = Path(_env("RAG_INDEX_DIR", str(REPO_ROOT / "rag" / "index")))

# --- Chunking & retrieval ---
CHUNK_SIZE = 1200          # karakter per chunk
CHUNK_OVERLAP = 200
TOP_K_DENSE = 20           # kandidat dari pencarian vektor (makna)
TOP_K_BM25 = 20            # kandidat dari pencarian kata kunci
RRF_K = 60                 # konstanta Reciprocal Rank Fusion
TOP_PAGES = int(_env("RAG_TOP_PAGES", "4"))  # halaman utuh yang dikirim ke LLM
NEIGHBOR_CHARS = 600       # potongan halaman sebelum/sesudah (tabel/kalimat terpotong)
# Jika kemiripan vektor tertinggi di bawah ambang ini, langsung "tidak ditemukan" tanpa LLM.
# Kalibrasi: pertanyaan relevan 0,52-0,72; pertanyaan di luar dokumen 0,20-0,40.
MIN_DENSE_SCORE = float(_env("RAG_MIN_SCORE", "0.3"))


@dataclass(frozen=True)
class SourceDoc:
    doc_id: str
    title: str                 # judul lengkap, dipakai di sitasi
    short_title: str           # judul pendek, ditempel di setiap chunk
    scope: str                 # versi/cakupan dokumen, ditunjukkan ke LLM
    pages: tuple[int, ...]     # halaman PDF (mulai dari 1) yang diindeks
    total_pages: int           # jumlah halaman berkas utuh, untuk validasi


def _pages(*ranges: int | tuple[int, int]) -> tuple[int, ...]:
    result: list[int] = []
    for r in ranges:
        start, end = (r, r) if isinstance(r, int) else r
        result.extend(range(start, end + 1))
    return tuple(result)


# Halaman yang dilewati: konsideran SK (Menimbang/Mengingat), sampul, daftar isi,
# formulir kosong, template, dan daftar pustaka. Halaman penetapan SK tetap diambil
# karena memuat nomor dan tanggal berlaku dokumen.
DOCUMENTS: tuple[SourceDoc, ...] = (
    SourceDoc(
        doc_id="TELU-001",
        title="Pedoman Akademik Universitas Telkom 2026",
        short_title="Pedoman Akademik 2026",
        scope="Peraturan Universitas Telkom No. PU.011/AKD01/AKD-BPA/2026.",
        pages=_pages(4, (9, 62)),
        total_pages=62,
    ),
    SourceDoc(
        doc_id="TELU-008",
        title="Panduan Pembelajaran di Luar Program Studi (PLPS) 2026",
        short_title="Panduan PLPS 2026",
        scope="Keputusan Wakil Rektor No. KWR1.032/AKD03/AKD-BPA/2026.",
        pages=_pages(4, (13, 93)),  # halaman 94+ berisi template
        total_pages=116,
    ),
    SourceDoc(
        doc_id="TELU-010",
        title="Panduan Penggunaan AI untuk Pembelajaran dan Pengajaran v1.0",
        short_title="Panduan Penggunaan AI v1.0",
        scope="Keputusan Wakil Rektor No. KWR1.031/AKD08/AKD-BPA/2025; versi 1.0, berlaku efektif 28 Agustus 2025.",
        pages=_pages(6, (13, 43)),
        total_pages=45,
    ),
    SourceDoc(
        doc_id="TELU-013",
        title="Pedoman Transkrip Aktivitas Kemahasiswaan (TAK) 2022",
        short_title="Pedoman TAK 2022",
        scope="Peraturan Universitas Telkom No. KR.362/MHS6/KMH-KKM/2022 (pedoman tahun 2022).",
        pages=_pages((4, 17)),
        total_pages=17,
    ),
    SourceDoc(
        doc_id="FIF-KP-002",
        title="Panduan Pelaksanaan Kerja Praktik Program Studi Sarjana Fakultas Informatika 2024",
        short_title="Panduan KP FIF 2024",
        scope="Keputusan Dekan FIF No. KD.785/AKD11/IF-DEK/2024; khusus Program Studi Sarjana Fakultas Informatika.",
        pages=_pages(1, (6, 39), (59, 61)),  # 40-58: formulir & contoh halaman
        total_pages=61,
    ),
    SourceDoc(
        doc_id="BDL-001",
        title="Panduan Profil dan Kegiatan Big Data Laboratory v1.2",
        short_title="Profil Big Data Lab 2026",
        scope="Versi 1.2 (15 November 2026); naskah untuk penelaahan internal, bukan surat keputusan.",
        pages=_pages((2, 11)),
        total_pages=11,
    ),
)

DOC_BY_ID = {doc.doc_id: doc for doc in DOCUMENTS}


def make_embeddings():
    """Model embedding Sumopod. Model yang sama wajib dipakai saat ingest dan saat mencari."""
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=EMBED_MODEL,
        api_key=SUMOPOD_API_KEY,
        base_url=SUMOPOD_BASE_URL,
        check_embedding_ctx_length=False,  # kirim teks apa adanya; chunk jauh di bawah batas token
        chunk_size=64,                     # jumlah teks per request
        max_retries=3,
        timeout=60,
    )


def make_chat_model():
    """Model chat Sumopod untuk menyusun jawaban dari konteks dokumen."""
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=CHAT_MODEL,
        api_key=SUMOPOD_API_KEY,
        base_url=SUMOPOD_BASE_URL,
        temperature=0,
        max_tokens=MAX_ANSWER_TOKENS,
        max_retries=2,
        timeout=60,
    )
