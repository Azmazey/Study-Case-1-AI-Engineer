# Telkom University & Big Data Assistant

Final Project AI Engineering Study Group, Big Data Lab (Study Case 1), Kelompok 1.
Assistant berbasis **LangChain + LangGraph + PostgreSQL** yang menjawab pertanyaan dari 6 PDF kampus/lab (RAG, lengkap dengan
file + nomor halaman) dan dari database operasional lab (Text-to-SQL), dengan memory percakapan. Antarmuka berupa dashboard web
bertema **retro pixel-art RPG** (menggantikan bot Telegram) yang memanggil `run_agent()` secara langsung.

## Anggota
| Anggota | Peran | Folder |
|---|---|---|
| Rainal Wibawa Hamara | RAG Engineer | `rag/` |
| _(isi nama)_ | SQL, Dashboard & Infrastruktur | `sql/`, `dashboard/`, `deploy/`, `tests/` |
| _(isi nama)_ | Agent LangGraph & Memory | `agent/` |

## Fitur
- **RAG**: hybrid retrieval (vektor + BM25, RRF) atas 6 PDF; setiap jawaban memuat file + halaman PDF; di luar dokumen dijawab "belum tersedia" tanpa mengarang.
- **Text-to-SQL**: pertanyaan bahasa sehari-hari → satu `SELECT` → PostgreSQL (role read-only, transaksi READ ONLY, timeout 5 dtk, maks 200 baris). Meminta klarifikasi bila anggota ambigu.
- **Agent LangGraph**: `rewrite → router → rag | sql | both | chat → compose`; memory per sesi (checkpoint PostgreSQL, fallback RAM); pertanyaan lanjutan ditulis ulang menjadi mandiri.
- **Bot Telegram** (opsional, long polling): `/start /reset /statistik /ekspor`, memory per chat; aktifkan lewat `COMPOSE_PROFILES=telegram`.
- **Dashboard pixel-art**: Entrance Room (pintu BIG DATA LAB 0607) dan AI Conversation Room (balon komik), lencana sumber RAG / SQL / RAG + SQL, tabel hasil SQL, bukti PDF, statistik + ekspor CSV.

## Arsitektur
```mermaid
flowchart LR
  U[Browser React pixel-art] -->|POST /api/chat| API[FastAPI dashboard/app.py]
  API -->|run_agent user_id,text| AG
  subgraph AG[agent LangGraph]
    RW[rewrite] --> RT{router}
    RT -->|rag| R[rag_search]
    RT -->|sql| S[sql_query]
    RT -->|both| R & S
    RT -->|chat| C
    R --> C[compose_answer]
    S --> C
  end
  R --> IDX[(rag/index embeddings + BM25)]
  S --> PG[(PostgreSQL role bot_ro)]
  AG -. memory thread_id=session .-> PG
  API -->|/api/summary| PG
```
`session_id` dashboard = `user_id` = `thread_id` memory. Lencana sumber dan tabel diambil dengan membungkus `rag_search` / `sql_query`
(`dashboard/trace.py`), jadi interface antaranggota tidak berubah.

## Teknologi & sumber data
Python 3.12, LangChain, LangGraph (+ PostgresSaver), PostgreSQL 17, FastAPI, React + Vite, PyMuPDF, rank-bm25, Sumopod (`glm-5.3-flash`, `text-embedding-3-small`).
Data: 6 PDF (hanya halaman relevan yang diindeks, lihat `rag/config.py`) dan database dummy 3 tabel (`anggota` 30, `kunjungan_lab` 240, `pembayaran_kas` 109 baris) dari `sql/init/`.

## Cara menjalankan
Prasyarat: Docker Desktop. API key Sumopod dari aslab.
```bash
cp .env.example .env          # isi password dan SUMOPOD_API_KEY (RO_PASSWORD huruf/angka saja)
docker compose up -d --build  # PostgreSQL (+schema, seed, role bot_ro) + dashboard
```
Buka **http://localhost:8000**, klik pintu, lalu bertanya. Cek kesiapan: `http://localhost:8000/api/health` → `agent: real`, `database: true`.
Reset database: `docker compose down -v`. Demo online: `cloudflared tunnel --url http://localhost:8000`.

Deploy gratis dan URL publik untuk demo: lihat [`docs/DEPLOY.md`](docs/DEPLOY.md).

Mode pengembangan (hot reload) dan detail UI: lihat [`dashboard/README.md`](dashboard/README.md). Ringkas:
```bash
docker compose up -d db && pip install -r requirements.txt
uvicorn dashboard.app:app --reload --port 8000        # root repo
cd dashboard/frontend && npm install && npm run dev   # http://localhost:5173
```
Logo Big Data Lab: simpan sebagai `dashboard/frontend/public/logo-bdl.png`.

## Pengujian
```bash
pytest tests -v                  # unit: guard SELECT, angka dataset, API, alur agent, format sitasi RAG (DB dibutuhkan untuk test_b)
python tests/runner.py           # 10 skenario wajib lewat run_agent -> tests/results.md (bahan Bab 4 laporan)
python tests/fake_llm.py         # LLM palsu (port 9009) untuk menguji seluruh kabel tanpa API key/biaya
# tests/test_integration.py otomatis dilewati bila agent tidak punya get_llm (butuh agent C versi baru)
```
10 skenario: 3 RAG, 4 SQL (28 anggota aktif, 240 kunjungan, 28 pengunjung unik, Rp2.255.000 dari 101 transaksi), 1 gabungan, 1 memory, 1 tidak ditemukan.
Isi jawaban RAG pada `results.md` wajib diverifikasi manual terhadap PDF.

## Keterbatasan
Data dummy dan tanpa login/role. Kas hanya mencatat penerimaan (tidak ada tunggakan/saldo); check-out kosong = belum tercatat.
Pertanyaan RAG hanya menjangkau halaman yang diindeks. Satu permintaan agent diproses bergantian di dashboard. Kualitas jawaban bergantung pada model Sumopod dan budget US$2.
Catatan penggabungan kode antaranggota: [`docs/CATATAN_INTEGRASI.md`](docs/CATATAN_INTEGRASI.md).
