# Dashboard "Big Data Lab 0607" (Anggota B)

Antarmuka retro pixel-art RPG untuk **Telkom University & Big Data Assistant**.
React (Vite) di depan, FastAPI di belakang, memanggil `run_agent(user_id, text)` milik Anggota C (`agent/graph.py`).

- **Entrance Room**: lorong, pintu BIG DATA LAB, ruang `0607`, klik pintu → animasi terbuka → masuk.
- **AI Conversation Room**: BDL-BOT (kiri) dan kamu (kanan), balon komik, animasi berpikir/bicara, efek mengetik, riwayat bisa di-scroll.
- Tiap jawaban diberi lencana sumber **RAG / SQL / RAG + SQL**, tabel hasil SQL, bukti PDF (file + halaman), dan tombol "Lihat SQL".
- Tombol samping: **Keluar** (kembali ke lorong), **Statistik** (kartu + grafik + unduh CSV), **Atur** (efek mengetik, kecepatan, suara 8-bit, kurangi animasi, contoh pertanyaan, percakapan baru).

## Arsitektur

```
Browser (React) --POST /api/chat--> FastAPI (dashboard/app.py)
                                      |-- trace.py   mencatat tool yang dipakai (RAG/SQL)
                                      |-- run_agent(session_id, text)   <- agent/graph.py (C)
                                      |        |-- rag_search()  <- rag/ (A)
                                      |        '-- sql_query()   <- sql/text2sql.py (B) -> PostgreSQL (role read-only)
Browser <--GET /api/summary-------- FastAPI -> execute_select() -> PostgreSQL
```

Interface tim **tidak diubah**: `run_agent` tetap mengembalikan `str`. Lencana sumber, tabel, dan sumber PDF
didapat dengan membungkus `rag_search()` dan `sql_query()` di `dashboard/trace.py` (hanya mencatat, tidak mengubah hasil).
Syaratnya `trace.instrument()` jalan sebelum `agent.graph` di-import (sudah diatur di `dashboard/app.py`).

## Struktur

```
dashboard/
  app.py          FastAPI: /api/chat, /api/summary, /api/export/ringkasan.csv, /api/health + sajikan frontend
  trace.py        pencatat pemakaian tool
  stub.py         pengganti run_agent sementara (DEMO_MODE=1 -> jawaban contoh)
  frontend/       React + Vite (src/, public/)
```

## Cara pakai

Prasyarat: Python 3.12, Node.js 20+ (untuk mengembangkan UI), Docker Desktop (untuk PostgreSQL).

### A. Lihat tampilannya saja (tanpa database dan API key)

```bash
pip install fastapi "uvicorn[standard]" psycopg[binary] python-dotenv
cd dashboard/frontend && npm install && npm run build && cd ../..
# macOS/Linux:  DEMO_MODE=1 uvicorn dashboard.app:app --port 8000
# Windows PowerShell:
$env:DEMO_MODE="1"; uvicorn dashboard.app:app --port 8000
```
Buka http://localhost:8000. Jawaban berupa contoh bertanda `[CONTOH DEMO]`; tombol Statistik butuh database.

### B. Mengembangkan (hot reload)

```bash
cp .env.example .env            # isi password; DATABASE_URL_RO harus cocok dengan RO_PASSWORD
docker compose up -d db         # PostgreSQL + schema + seed + role bot_ro
pip install -r requirements.txt
uvicorn dashboard.app:app --reload --port 8000     # terminal 1 (jalankan dari ROOT repo)
cd dashboard/frontend && npm install && npm run dev  # terminal 2 -> http://localhost:5173
```
Vite meneruskan `/api` ke port 8000, jadi tidak perlu mengatur CORS.

### C. Satu container (untuk demo/deploy)

```bash
cp .env.example .env
docker compose up --build -d
```
Buka http://localhost:8000 (ganti dengan `APP_PORT`). Frontend di-build otomatis di `deploy/Dockerfile`.
Mengubah schema/seed? Jalankan `docker compose down -v` dulu, karena init database hanya berjalan saat volume baru.

### Akses saat demo (URL publik)

Paling cepat dari laptop yang menjalankan container: `cloudflared tunnel --url http://localhost:8000`
(atau ngrok) lalu bagikan URL yang muncul. Alternatif: deploy `deploy/Dockerfile` ke layanan container
(Render, Railway, dll.) dengan PostgreSQL terkelola, lalu isi variabel di `.env.example` lewat environment layanan itu.
Pastikan laptop dan tunnel tetap hidup selama demo, dan kredensial tidak masuk repo.

## Menambahkan logo Big Data Lab

Simpan sebagai `dashboard/frontend/public/logo-bdl.png` (persegi, latar transparan disarankan), lalu `npm run build`
(atau cukup refresh saat `npm run dev`). Logo muncul di pelat pintu. Sebelum file ada, dipakai logo sementara.

## API

| Endpoint | Keterangan |
|---|---|
| `POST /api/chat` | `{session_id, message}` → `{answer, kind, sources[], tables[], sql[], not_found, clarification}` |
| `GET /api/summary` | kartu ringkasan + data grafik (SQL read-only) |
| `GET /api/export/ringkasan.csv` | ekspor ringkasan bulanan (fitur opsional E.3) |
| `GET /api/health` | `{agent: real|stub|demo, database: bool}` |

`session_id` dibuat di browser dan dipakai sebagai `thread_id` memory agent (sesuai kesepakatan tim).

## Tes

```bash
pytest tests/test_b.py -v     # butuh database (angka dataset, keamanan SELECT-only)
pytest tests/test_api.py -v   # API dashboard, tanpa database
python tests/runner.py        # 10 skenario uji (butuh agent C + API key)
```

## Alur Git (branch sendiri)

```bash
git status                    # pastikan .venv, .env, node_modules TIDAK muncul
git add .gitignore .gitattributes .dockerignore .env.example requirements.txt docker-compose.yml deploy dashboard sql tests
git commit -m "feat(B): dashboard pixel-art React + FastAPI, tes API, Docker"
git push -u origin <nama-branch-kamu>
```
Lalu buka Pull Request ke `main` dan minta satu anggota lain mereview. Commit juga `dashboard/frontend/package-lock.json`.

## Masalah umum

- **Halaman putih / "Frontend belum di-build"**: jalankan `npm run build` di `dashboard/frontend`.
- **Badge "MODE STUB"**: `agent.graph` gagal di-import (paket belum terpasang? jalankan `pip install -r requirements.txt`); lihat log uvicorn.
- **Jawaban berisi pesan "API key"**: isi `SUMOPOD_API_KEY` di `.env`, lalu restart server.
- **Statistik gagal dimuat**: database belum jalan atau `DATABASE_URL_RO` tidak cocok dengan `RO_PASSWORD`.
- **Skrip `.sh` error di container (Windows)**: pastikan `.gitattributes` ikut ter-commit agar line ending tetap LF.

## Keterbatasan

Tampilan memakai data dummy; tidak ada login. Efek suara dan animasi bisa dimatikan di Pengaturan.
Riwayat percakapan disimpan di browser (localStorage), sedangkan memory agent disimpan di server per `session_id`.
