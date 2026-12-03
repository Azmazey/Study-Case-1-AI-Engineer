"""Ingestion RAG: PDF -> teks per halaman -> chunk -> embedding -> index di rag/index/.

Jalankan dari root repo:
    python -m rag.ingest --dry-run   # cek ekstraksi, chunk, dan estimasi biaya (tanpa API)
    python -m rag.ingest             # buat embedding (memakai budget Sumopod), lalu simpan index

Index cukup dibuat sekali. Ulangi hanya jika daftar halaman, cara chunking, atau model
embedding berubah.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag import config
from rag.pdf_text import extract_pages, find_pdf

# Harga per 1 juta token (daftar study group), untuk estimasi biaya saja.
EMBED_PRICE_PER_1M = {
    "text-embedding-3-small": 0.02,
    "text-embedding-3-large": 0.13,
    "gemini/gemini-embedding-001": 0.15,
}


def build_chunks(docs_dir: Path) -> tuple[list[dict], dict[str, dict[str, str]], list[dict]]:
    """Kembalikan (chunks, teks per halaman, ringkasan per dokumen)."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", "; ", ", ", " ", ""],
    )
    chunks: list[dict] = []
    page_texts: dict[str, dict[str, str]] = {}
    summary: list[dict] = []

    for doc in config.DOCUMENTS:
        pdf_path = find_pdf(doc.doc_id, docs_dir)
        pages, total = extract_pages(pdf_path, doc.pages)
        if total != doc.total_pages:
            print(f"  ! {doc.doc_id}: berkas berisi {total} halaman, katalog mencatat {doc.total_pages}. Cek versi PDF.")

        page_texts[doc.doc_id] = {str(page): text for page, text in pages.items()}
        n_before = len(chunks)
        for page, text in pages.items():
            for i, piece in enumerate(splitter.split_text(text)):
                chunks.append({
                    "id": f"{doc.doc_id}:p{page}:c{i}",
                    "doc_id": doc.doc_id,
                    "file": pdf_path.name,
                    "page": page,
                    # Judul dokumen ditempel agar pertanyaan seperti "panduan KP ..." ikut cocok.
                    "text": f"{doc.short_title} ({doc.doc_id})\n{piece}",
                })
        summary.append({
            "doc_id": doc.doc_id,
            "file": pdf_path.name,
            "pages_selected": len(doc.pages),
            "pages_indexed": sorted(pages),
            "chunks": len(chunks) - n_before,
        })
    return chunks, page_texts, summary


def estimate_tokens(texts: list[str]) -> int:
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return sum(len(enc.encode(t)) for t in texts)
    except Exception:  # tiktoken tidak tersedia: perkiraan kasar
        return sum(len(t) for t in texts) // 3


def embed_texts(texts: list[str]) -> np.ndarray:
    embeddings = config.make_embeddings()
    batch = 64
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch):
        vectors.extend(embeddings.embed_documents(texts[start:start + batch]))
        print(f"  embedding {min(start + batch, len(texts))}/{len(texts)}")
    return np.asarray(vectors, dtype=np.float32)


def save_index(chunks: list[dict], vectors: np.ndarray, page_texts: dict, summary: list[dict]) -> Path:
    out = config.INDEX_DIR
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "embeddings.npy", vectors)
    with open(out / "chunks.jsonl", "w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    (out / "pages.json").write_text(json.dumps(page_texts, ensure_ascii=False, indent=1), encoding="utf-8")
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "embed_model": config.EMBED_MODEL,
        "dimensions": int(vectors.shape[1]),
        "chunk_size": config.CHUNK_SIZE,
        "chunk_overlap": config.CHUNK_OVERLAP,
        "total_chunks": len(chunks),
        "documents": summary,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Bangun index RAG dari PDF.")
    parser.add_argument("--dry-run", action="store_true", help="tanpa memanggil API: tampilkan statistik dan contoh chunk")
    parser.add_argument("--docs-dir", type=Path, default=config.DOCS_DIR, help="folder PDF (default: RAG_DOCS_DIR)")
    args = parser.parse_args()

    print(f"Membaca PDF dari: {args.docs_dir}")
    chunks, page_texts, summary = build_chunks(args.docs_dir)
    for s in summary:
        print(f"  {s['doc_id']:<11} {len(s['pages_indexed']):>3}/{s['pages_selected']:<3} halaman -> {s['chunks']:>4} chunk")
    tokens = estimate_tokens([c["text"] for c in chunks])
    price = EMBED_PRICE_PER_1M.get(config.EMBED_MODEL)
    cost = f"~US${tokens / 1e6 * price:.4f}" if price else "harga model tidak diketahui"
    print(f"Total {len(chunks)} chunk, ~{tokens:,} token embedding ({config.EMBED_MODEL}: {cost})")

    if args.dry_run:
        sample = next(c for c in chunks if c["doc_id"] == "TELU-013" and c["page"] == 9)
        print("\nContoh chunk", sample["id"], "\n" + "-" * 60 + "\n" + sample["text"][:800])
        return 0

    if not config.SUMOPOD_API_KEY:
        print("SUMOPOD_API_KEY belum diisi di .env", file=sys.stderr)
        return 1
    started = time.perf_counter()
    vectors = embed_texts([c["text"] for c in chunks])
    out = save_index(chunks, vectors, page_texts, summary)
    print(f"Index tersimpan di {out} ({vectors.shape[0]} vektor x {vectors.shape[1]} dimensi, {time.perf_counter() - started:.0f} detik)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
