"""Retrieval hybrid (vektor + BM25) dan fungsi rag_search() untuk agent.

Interface yang disepakati tim:
    rag_search(query: str) -> {"answer": str, "sources": [{"file": str, "page": int}]}
                            | {"found": False}
Fungsi ini tidak pernah melempar error. Kegagalan teknis dikembalikan sebagai
{"found": False, "error": "<pesan yang jelas>"} agar agent bisa membedakannya dari
"tidak ada di dokumen".

Coba dari terminal (root repo):
    python -m rag.retriever "Berapa TAK juara 1 kompetisi Belmawa nasional?"
    python -m rag.retriever --retrieve-only "bobot penilaian KP"
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import openai
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.vectorstores import InMemoryVectorStore
from rank_bm25 import BM25Okapi

from rag import config
from rag.prompts import HUMAN_PROMPT, NOT_FOUND, SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# Kata umum (termasuk kata tanya) yang diabaikan BM25 agar tidak mendominasi skor.
STOPWORDS = frozenset("""
    yang dan di ke dari untuk dengan pada adalah dalam atau ini itu tersebut oleh sebagai akan
    dapat bisa juga serta bagi kepada para agar jika apabila maka sudah telah ada yg nya saja
    apa apakah berapa bagaimana kapan dimana mana siapa mengapa kenapa jelaskan sebutkan tolong
    mohon saya aku kamu tentang menurut soal mengenai the of and
""".split())
_TOKEN_RE = re.compile(r"\w+")
_CITE_RUN_RE = re.compile(r"\[\s*\d+(?:\s*[,;]\s*\d+)*\s*\](?:\s*\[\s*\d+(?:\s*[,;]\s*\d+)*\s*\])*")
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS]


class IndexNotReady(RuntimeError):
    """Index belum dibuat atau tidak cocok dengan konfigurasi."""


@dataclass
class ContextBlock:
    doc_id: str
    file: str
    page: int
    text: str
    note: str = ""  # diisi untuk potongan halaman tetangga


@dataclass
class SearchResult:
    blocks: list[ContextBlock]
    best_dense: float                      # kemiripan cosine tertinggi (0-1)
    pages: list[tuple[str, int]] = field(default_factory=list)


class RagIndex:
    """Index yang dibuat oleh rag.ingest, dimuat ke memori."""

    def __init__(self, index_dir: Path):
        manifest_path = index_dir / "manifest.json"
        if not manifest_path.exists():
            raise IndexNotReady("Index RAG belum dibuat. Jalankan: python -m rag.ingest")
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if self.manifest["embed_model"] != config.EMBED_MODEL:
            raise IndexNotReady(
                f"Index dibuat dengan model {self.manifest['embed_model']}, sedangkan SUMOPOD_EMBED_MODEL="
                f"{config.EMBED_MODEL}. Samakan modelnya atau jalankan ulang: python -m rag.ingest"
            )

        with open(index_dir / "chunks.jsonl", encoding="utf-8") as f:
            self.chunks = [json.loads(line) for line in f]
        vectors = np.load(index_dir / "embeddings.npy")
        if len(vectors) != len(self.chunks):
            raise IndexNotReady("Index tidak lengkap (jumlah vektor != jumlah chunk). Jalankan ulang: python -m rag.ingest")
        raw_pages = json.loads((index_dir / "pages.json").read_text(encoding="utf-8"))
        self.pages = {(doc_id, int(p)): text for doc_id, pages in raw_pages.items() for p, text in pages.items()}
        self.files = {chunk["doc_id"]: chunk["file"] for chunk in self.chunks}

        # Vector store LangChain. Vektor sudah dihitung saat ingest, jadi dimasukkan langsung
        # (format sama dengan InMemoryVectorStore.add_documents) tanpa memanggil API lagi.
        self.store = InMemoryVectorStore(embedding=config.make_embeddings())
        for i, (chunk, vector) in enumerate(zip(self.chunks, vectors)):
            self.store.store[chunk["id"]] = {
                "id": chunk["id"], "vector": vector, "text": chunk["text"], "metadata": {"idx": i},
            }
        self.bm25 = BM25Okapi([tokenize(chunk["text"]) for chunk in self.chunks])

    def search(self, query: str, top_pages: int = config.TOP_PAGES) -> SearchResult:
        # 1) Pencarian makna (embedding + cosine similarity).
        dense = self.store.similarity_search_with_score(query, k=config.TOP_K_DENSE)
        dense_ids = [doc.metadata["idx"] for doc, _ in dense]
        best_dense = dense[0][1] if dense else 0.0

        # 2) Pencarian kata kunci (BM25): kuat untuk istilah persis seperti "Belmawa", "KP-02".
        bm25_ids: list[int] = []
        tokens = tokenize(query)
        if tokens:
            scores = self.bm25.get_scores(tokens)
            bm25_ids = [int(i) for i in np.argsort(scores)[::-1][:config.TOP_K_BM25] if scores[i] > 0]

        # 3) Gabungkan kedua peringkat dengan Reciprocal Rank Fusion.
        fused: dict[int, float] = {}
        for ranking in (dense_ids, bm25_ids):
            for rank, idx in enumerate(ranking):
                fused[idx] = fused.get(idx, 0.0) + 1.0 / (config.RRF_K + rank + 1)

        # 4) Naikkan ke level halaman: chunk terbaik menentukan halaman yang dikirim utuh ke LLM.
        pages: list[tuple[str, int]] = []
        for idx in sorted(fused, key=fused.get, reverse=True):
            key = (self.chunks[idx]["doc_id"], self.chunks[idx]["page"])
            if key not in pages:
                pages.append(key)
                if len(pages) == top_pages:
                    break
        return SearchResult(blocks=self._blocks(pages), best_dense=best_dense, pages=pages)

    def _blocks(self, pages: list[tuple[str, int]]) -> list[ContextBlock]:
        """Halaman terpilih + potongan halaman sebelum/sesudahnya (tabel sering terpotong)."""
        n = config.NEIGHBOR_CHARS
        blocks: list[ContextBlock] = []
        added: set[tuple[str, int, str]] = set()

        def add(doc_id: str, page: int, text: str, note: str = "") -> None:
            if (doc_id, page, note) not in added:
                added.add((doc_id, page, note))
                blocks.append(ContextBlock(doc_id, self.files[doc_id], page, text, note))

        for doc_id, page in pages:
            prev_text = self.pages.get((doc_id, page - 1))
            if prev_text and (doc_id, page - 1) not in pages:
                add(doc_id, page - 1, _tail(prev_text, n), "potongan akhir halaman")
            add(doc_id, page, self.pages[(doc_id, page)])
            next_text = self.pages.get((doc_id, page + 1))
            if next_text and (doc_id, page + 1) not in pages:
                add(doc_id, page + 1, _head(next_text, n), "potongan awal halaman")
        return blocks


def _head(text: str, n: int) -> str:
    if len(text) <= n:
        return text
    cut = text.rfind("\n", 0, n)
    return text[: cut if cut > n // 2 else n] + " ..."


def _tail(text: str, n: int) -> str:
    if len(text) <= n:
        return text
    start = len(text) - n
    cut = text.find("\n", start)
    return "... " + text[cut + 1 if 0 <= cut < start + n // 2 else start:]


def format_context(blocks: list[ContextBlock]) -> str:
    parts = []
    for n, block in enumerate(blocks, start=1):
        doc = config.DOC_BY_ID[block.doc_id]
        header = f"[{n}] {block.doc_id} | {doc.title} | halaman PDF {block.page}"
        if block.note:
            parts.append(f"{header} ({block.note})\n{block.text}")
        else:
            parts.append(f"{header}\nKeterangan dokumen: {doc.scope}\n{block.text}")
    return "\n\n".join(parts)


def finalize_answer(raw: str, blocks: list[ContextBlock]) -> dict:
    """Ubah jawaban LLM menjadi format interface; penanda [n] diganti dokumen + halaman."""
    text = _THINK_RE.sub("", raw or "").strip()
    has_citation = bool(_CITE_RUN_RE.search(text))
    if not text or (NOT_FOUND in text and not has_citation):
        return {"found": False}
    text = text.replace(NOT_FOUND, "").strip()

    used: list[int] = []

    def to_label(match: re.Match) -> str:
        labels: list[str] = []
        for num in re.findall(r"\d+", match.group(0)):
            n = int(num)
            if 1 <= n <= len(blocks):
                if n not in used:
                    used.append(n)
                label = f"{blocks[n - 1].doc_id} hlm. {blocks[n - 1].page}"
                if label not in labels:
                    labels.append(label)
        return f"[{'; '.join(labels)}]" if labels else ""

    body = _CITE_RUN_RE.sub(to_label, text).strip()
    if not used:  # model lupa memberi penanda: rujuk halaman teratas
        used = [next(i for i, b in enumerate(blocks, start=1) if not b.note)]

    sources, lines, seen = [], [], set()
    for n in used:
        block = blocks[n - 1]
        if (block.file, block.page) in seen:
            continue
        seen.add((block.file, block.page))
        sources.append({"file": block.file, "page": block.page})
        lines.append(f"- {block.doc_id} {config.DOC_BY_ID[block.doc_id].title}, halaman PDF {block.page}")
    return {"answer": f"{body}\n\nSumber:\n" + "\n".join(lines), "sources": sources}


_lock = threading.Lock()
_index: RagIndex | None = None
_chain = None


def get_index() -> RagIndex:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = RagIndex(config.INDEX_DIR)
    return _index


def get_chain():
    global _chain
    if _chain is None:
        with _lock:
            if _chain is None:
                prompt = ChatPromptTemplate.from_messages([("system", SYSTEM_PROMPT), ("human", HUMAN_PROMPT)])
                _chain = prompt | config.make_chat_model() | StrOutputParser()
    return _chain


def _api_error_message(exc: openai.APIStatusError) -> str:
    messages = {
        401: "API key Sumopod tidak valid. Cek SUMOPOD_API_KEY di .env.",
        402: "Saldo/anggaran Sumopod habis. Hubungi aslab.",
        403: "Akses ditolak Sumopod (model mungkin tidak diizinkan untuk API key ini).",
        404: f"Model '{config.CHAT_MODEL}' atau '{config.EMBED_MODEL}' tidak tersedia di Sumopod.",
        429: "Batas pemakaian Sumopod tercapai. Coba lagi sebentar lagi.",
    }
    return messages.get(exc.status_code, f"Sumopod mengembalikan error {exc.status_code}.")


def rag_search(query: str) -> dict:
    """Jawab pertanyaan dari dokumen PDF beserta sumber (file + nomor halaman PDF)."""
    started = time.perf_counter()
    try:
        question = (query or "").strip()
        if not question:
            return {"found": False, "error": "Pertanyaan kosong."}
        if not config.SUMOPOD_API_KEY:
            return {"found": False, "error": "SUMOPOD_API_KEY belum diisi di file .env."}

        result = get_index().search(question)
        logger.info("retrieval %.3f: %s", result.best_dense, result.pages)
        if not result.blocks or result.best_dense < config.MIN_DENSE_SCORE:
            return {"found": False}

        raw = get_chain().invoke({"context": format_context(result.blocks), "question": question})
        return finalize_answer(raw, result.blocks)
    except IndexNotReady as exc:
        return {"found": False, "error": str(exc)}
    except openai.APIStatusError as exc:
        logger.warning("Sumopod error: %s", exc)
        return {"found": False, "error": _api_error_message(exc)}
    except openai.APIConnectionError:
        return {"found": False, "error": "Tidak dapat terhubung ke Sumopod. Cek koneksi internet."}
    except Exception as exc:  # fungsi ini tidak boleh melempar error ke agent
        logger.exception("rag_search gagal")
        return {"found": False, "error": f"Terjadi kesalahan pada pencarian dokumen ({type(exc).__name__})."}
    finally:
        logger.info("rag_search selesai dalam %.1f detik", time.perf_counter() - started)


def main() -> None:
    parser = argparse.ArgumentParser(description="Coba RAG dari terminal.")
    parser.add_argument("question", nargs="+", help="pertanyaan")
    parser.add_argument("--retrieve-only", action="store_true", help="hanya tampilkan halaman yang terambil (tanpa LLM)")
    args = parser.parse_args()
    question = " ".join(args.question)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    result = get_index().search(question)
    print(f"Kemiripan vektor tertinggi: {result.best_dense:.3f} (ambang {config.MIN_DENSE_SCORE})")
    for block in result.blocks:
        print(f"  - {block.doc_id} hlm. {block.page}" + (f" ({block.note})" if block.note else ""))
    if not args.retrieve_only:
        print(json.dumps(rag_search(question), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
