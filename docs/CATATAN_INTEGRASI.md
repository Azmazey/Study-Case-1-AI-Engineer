# Catatan integrasi A + B + C

Perubahan yang dilakukan saat menggabungkan tiga branch (dibaca sebelum review PR):

1. **Struktur `agent/` (C)**: paket C semula `graph/`, `logic/`, `memory/` di root (nama terlalu umum dan tidak sesuai kesepakatan `agent/`).
   Diratakan menjadi `agent/{graph,nodes,state,llm,prompts,stubs,memory}.py`; import diubah ke `agent.*`. Logika tidak diubah.
   `from agent.graph import run_agent` sekarang valid (dipakai dashboard dan `tests/runner.py`).
2. **`agent/nodes.py`**: sebelumnya, bila `import rag` / `sql.text2sql` gagal (mis. dependensi belum terpasang), agent diam-diam memakai
   **stub berisi data palsu**. Sekarang stub hanya dipakai bila `USE_STUBS=true`; selain itu kegagalan dikembalikan sebagai pesan yang jelas.
3. **`agent/prompts.py`**: `ROUTER_SYSTEM_PROMPT` terdefinisi dua kali (yang pertama tertimpa); duplikat dihapus, perilaku sama.
4. **`docker-compose.yml`**: ditambah `DATABASE_URL` (koneksi tulis ke `db:5432`) agar memory agent memakai PostgresSaver di dalam Docker.
5. **`requirements.txt`**: satu file gabungan (+ `langgraph`, `langgraph-checkpoint-postgres`, `pymupdf`).
6. **`.env.example`**: gabungan variabel A, B, C (`SUMOPOD_FALLBACK_MODELS`, `USE_STUBS`, `DEMO_MODE`).
7. **Tes baru**: `tests/test_agent.py` (alur agent offline) dan `tests/fake_llm.py` (server LLM palsu untuk uji kabel end-to-end).

Yang BELUM bisa diuji tanpa API key asli: kualitas jawaban LLM (router, Text-to-SQL, penyusunan jawaban RAG) dan `tests/test_rag.py` bagian integrasi.
Jalankan `python tests/runner.py` dengan `.env` berisi key asli sebelum demo.

## Pembaruan (versi final)
- Bagian B memakai versi terbaru dari tim: bot Telegram, `sql/summary.py`, perbaikan `text2sql.py` (strip `<think>`), `trace.py` yang lebih tahan, tes `fakes.py`/`test_integration.py`/`test_telegram.py`.
- `docker-compose.yml`: selain `MEMORY_DATABASE_URL` ditambahkan `DATABASE_URL` (dibaca `agent/memory.py`) supaya memory agent tetap tersimpan di PostgreSQL tanpa mengubah kode C.
- `tests/test_integration.py`: dilewati otomatis (bukan error) bila `agent.nodes.get_llm` tidak ada; alur agent tetap diuji oleh `tests/test_agent.py`.

## Perbaikan setelah uji dengan LLM asli (glm-5.3-flash)
1. **`sql/text2sql.py`**: error `Expecting value: line 1 column 1` = isi jawaban LLM kosong karena model reasoning menghabiskan jatah 600 token.
   Jatah dinaikkan (2500 perencanaan, 1500 jawaban), keluaran kosong/bukan JSON dicoba ulang (maks 3x), jawaban akhir kosong memakai fallback.
2. **`agent/nodes.py` + `agent/prompts.py`** (folder C): pertanyaan gabungan kini dipecah (`_split_query`) menjadi bagian SQL dan bagian dokumen,
   karena kalimat utuh membuat kemiripan vektor RAG di bawah ambang sehingga RAG menjawab "tidak ditemukan". Gagal memecah = perilaku lama.
   Permintaan "kirim PDF" dijawab jujur (fitur Google Drive belum ada) dan tidak lagi memicu RAG. Prompt compose dirapikan (tanpa judul besar,
   tidak mengutip pesan error mentah). **Beri tahu pemilik agent/ agar perubahan ini tidak bentrok saat merge.**
3. Tes baru: `test_b.py` (3 tes ketahanan SQL), `test_agent.py` (pemecahan, fallback, permintaan PDF).

## Perbaikan memory (rewrite) setelah log uji kedua
Gejala: setelah menanyakan kunjungan Bima, pertanyaan "Berapa penerimaan uang yang masuk pada Oktober 2026?" dijawab untuk Bima saja.
Penyebab: `rewrite_node` meminta LLM melengkapi pertanyaan dari riwayat dan LLM menyisipkan nama anggota yang tidak ditanyakan.
Perbaikan (folder C, `agent/nodes.py` + `agent/prompts.py`): (1) pertanyaan yang sudah lengkap (lebih dari 6 kata dan tanpa kata rujukan seperti
"kalau/tadi/dia/-nya") tidak ditulis ulang sama sekali; (2) prompt rewrite diperketat dengan aturan dan contoh: dilarang menambah nama/kode/periode
yang tidak disebut. Pertanyaan lanjutan ("Kalau berdasarkan periode kas Oktober?") tetap ditulis ulang. Tes: `tests/test_agent.py`.
