"""Ekstraksi teks per halaman dari PDF (PyMuPDF) dan pembersihan ringan."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import pymupdf

MIN_PAGE_CHARS = 80  # halaman lebih pendek dari ini (judul bab, keterangan gambar) dilewati
_SPACES = re.compile(r"[ \t ​]+")
_DIGITS = re.compile(r"\d+")


def find_pdf(doc_id: str, docs_dir: Path) -> Path:
    matches = sorted(docs_dir.glob(f"{doc_id}-*.pdf"))
    if not matches:
        raise FileNotFoundError(f"PDF {doc_id} tidak ditemukan di {docs_dir}. Atur RAG_DOCS_DIR di .env.")
    return matches[0]


def _page_lines(page: pymupdf.Page) -> list[str]:
    """Satu baris per blok teks (paragraf atau sel tabel), urut sesuai struktur PDF.

    Urutan bawaan PDF dipakai (bukan diurutkan ulang per koordinat) karena pada dokumen
    ini cara tersebut menjaga isi tabel tetap berurutan baris demi baris.
    """
    lines = []
    for block in page.get_text("blocks"):
        if block[6] != 0:  # 1 = blok gambar
            continue
        text = block[4].replace("�", "-").replace("\n", " ")
        text = _SPACES.sub(" ", text).strip()
        if text:
            lines.append(text)
    return lines


def extract_pages(pdf_path: Path, pages: Iterable[int]) -> tuple[dict[int, str], int]:
    """Kembalikan ({nomor halaman PDF: teks}, jumlah halaman berkas).

    Header/footer yang berulang di banyak halaman (mis. judul dokumen di atas setiap
    halaman) dibuang agar tidak mengotori chunk.
    """
    with pymupdf.open(pdf_path) as pdf:
        total = pdf.page_count
        raw = {p: _page_lines(pdf[p - 1]) for p in pages if 1 <= p <= total}

    def key(line: str) -> str:
        return _DIGITS.sub("#", line)  # nomor halaman di header tidak membuat baris berbeda

    counts = Counter(k for lines in raw.values() for k in {key(line) for line in lines})
    min_repeat = max(3, len(raw) // 2)
    repeated = {k for k, n in counts.items() if n >= min_repeat and len(k) >= 8 and any(c.isalpha() for c in k)}

    result = {}
    for page, lines in raw.items():
        text = "\n".join(line for line in lines if key(line) not in repeated)
        if len(text) >= MIN_PAGE_CHARS:
            result[page] = text
    return result, total
