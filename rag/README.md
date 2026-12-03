# RAG: Jawaban dari Dokumen Kampus & Lab

Komponen RAG milik Anggota A. Menjawab pertanyaan dari 6 PDF studi kasus beserta **nama file dan nomor halaman PDF** sebagai bukti.

## Cara memakai (untuk agent / anggota lain)

```python
from rag import rag_search

rag_search("Berapa TAK yang didapat dari perlombaan belmawa?")
```

| Kondisi | Output |
|---|---|
| Ditemukan | `{"answer": "... [TELU-013 hlm. 9]\n\nSumber:\n- TELU-013 ..., halaman PDF 9", "sources": [{"file": "TELU-013-....pdf", "page": 9}]}` |
| Tidak ada di dokumen | `{"found": False}` |
| Gagal teknis (API key, koneksi, index) | `{"found": False, "error": "pesan yang jelas"}` |

- `rag_search` **tidak pernah melempar exception**.
- `answer` sudah berisi sitasi di dalam teks (`[TELU-010 hlm. 39]`) dan daftar `Sumber:` di akhir. Jadi teks ini bisa langsung ditampilkan.
- Input harus pertanyaan yang **berdiri sendiri**. Pertanyaan lanjutan seperti "kalau yang tingkat nasional?" perlu ditulis ulang dulu oleh agent memakai memory sebelum dikirim ke `rag_search`.
- Nomor halaman = urutan halaman di berkas PDF (mulai dari 1), **bukan** nomor yang tercetak di dokumen.

## Setup

1. Pakai Python 3.12, lalu dari root repo jalankan:
   ```
   pip install -r rag/requirements.txt
   ```
2. Buat file `.env` di root repo (jangan di-commit):
   ```
   SUMOPOD_API_KEY=<dari aslab>
   SUMOPOD_BASE_URL=https://ai.sumopod.com/v1
   SUMOPOD_CHAT_MODEL=glm-5.3-flash
   SUMOPOD_EMBED_MODEL=text-embedding-3-small
   RAG_DOCS_DIR=<folder berisi 6 PDF>   # hanya perlu saat ingest
   ```
   Variabel opsional: `RAG_CHAT_MODEL` (model khusus RAG), `RAG_TOP_PAGES` (default 4), `RAG_MIN_SCORE` (default 0.3), `RAG_MAX_TOKENS`, `RAG_INDEX_DIR`.
3. Index sudah tersedia di `rag/index/` dan ikut di-commit, jadi tidak perlu ingest lagi. Ingest ulang hanya kalau daftar halaman, cara chunking, atau model embedding berubah:
   ```
   python -m rag.ingest --dry-run   # cek hasil ekstraksi + estimasi biaya, tanpa API
   python -m rag.ingest             # buat ulang index
   ```
4. Mencoba dan menguji:
   ```
   python -m rag.retriever "Bagaimana ketentuan penggunaan AI jika RPS belum mengaturnya?"
   python -m rag.retriever --retrieve-only "bobot penilaian KP"
   python -m pytest tests/test_rag.py -v
   ```

## Rancangan

| Tahap | Pilihan | Alasan |
|---|---|---|
| Sumber | 6 PDF. Hanya halaman isi yang diindeks (daftarnya di `config.DOCUMENTS`) | Konsideran SK, sampul, daftar isi, formulir kosong, template, dan daftar pustaka hanya menambah noise |
| Ekstraksi | PyMuPDF per halaman, mengikuti urutan blok asli PDF. Header/footer yang berulang dibuang | Setiap teks tersimpan bersama nomor halaman PDF-nya, dan isi tabel tetap terbaca baris demi baris |
| Chunking | `RecursiveCharacterTextSplitter` 1.200 karakter, overlap 200, tidak melewati batas halaman. Judul dokumen ditempel di setiap chunk | Setiap chunk hanya punya satu nomor halaman, dan pertanyaan yang menyebut dokumen ("panduan KP ...") tetap cocok |
| Embedding | `text-embedding-3-small` lewat Sumopod | Murah (US$0,02 per 1 juta token) dan mendukung bahasa Indonesia |
| Vector store | `InMemoryVectorStore` LangChain (cosine), disimpan sebagai `embeddings.npy` + `chunks.jsonl` | Korpus kecil, jadi pencarian exact sudah cepat tanpa server atau library native tambahan |
| Retrieval | Hybrid: 20 kandidat vektor + 20 kandidat BM25, digabung dengan Reciprocal Rank Fusion, diambil 4 halaman teratas | Vektor menangkap makna dan parafrase, BM25 menangkap istilah persis (Belmawa, PLPS, KP-02) |
| Konteks ke LLM | Halaman utuh, ditambah potongan akhir halaman sebelumnya dan awal halaman sesudahnya | Tabel dan kalimat sering terpotong antarhalaman (tabel TAK Belmawa hlm. 9→10, bobot nilai KP hlm. 20→21) |
| Generasi | `ChatOpenAI` (`glm-5.3-flash`), temperature 0, prompt yang membatasi jawaban pada konteks | LLM hanya menulis penanda `[n]`. Kode yang mengubahnya menjadi file + halaman, jadi sitasi tidak bisa dikarang |
| Tidak ditemukan | (1) kemiripan vektor di bawah ambang: langsung `found: False` tanpa memanggil LLM; (2) LLM menjawab `TIDAK_DITEMUKAN` | Tidak mengarang jawaban, dan hemat budget |

## File

| File | Isi |
|---|---|
| `config.py` | Variabel `.env`, katalog dokumen & halaman yang diindeks, parameter, klien Sumopod |
| `pdf_text.py` | Ekstraksi dan pembersihan teks per halaman |
| `ingest.py` | Membangun index: PDF → chunk → embedding → `index/` |
| `retriever.py` | Hybrid retrieval dan `rag_search()` |
| `prompts.py` | Prompt penyusun jawaban |
| `index/` | Hasil ingest: `manifest.json`, `chunks.jsonl`, `embeddings.npy`, `pages.json` |

## Catatan Windows

Kalau muncul error `An Application Control policy has blocked this file`, berarti Smart App Control Windows sedang memblokir library Python (misalnya `langchain-openai`). Matikan lewat Windows Security → App & browser control → Smart App Control, atau jalankan proyek di WSL/Docker.
