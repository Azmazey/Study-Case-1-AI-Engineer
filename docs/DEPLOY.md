# Panduan Deploy (gratis) dari nol

Aplikasi = 2 container (PostgreSQL + dashboard/bot). Memakai ±140 MB RAM, jadi ringan.
Dua cara, pilih salah satu (atau keduanya: A untuk cadangan, B untuk utama).

| | A. Laptop + Cloudflare Tunnel | B. Server gratis Oracle Cloud |
|---|---|---|
| Biaya / kartu kredit | Gratis / tidak perlu | Gratis / perlu kartu untuk verifikasi |
| Waktu setup | ±10 menit | ±45 menit (kapasitas gratis kadang penuh) |
| Selalu menyala | Tidak (laptop harus hidup) | Ya |
| Cocok untuk | Demo presentasi | Bot Telegram yang aktif terus |

## Langkah 0. Siapkan
1. Akun GitHub dan repo tim (private boleh). Docker Desktop terpasang di laptop (Windows: aktifkan WSL2).
2. `SUMOPOD_API_KEY` dari aslab.
3. (Opsional, bila memakai Telegram) buka Telegram, chat **@BotFather** → `/newbot` → ikuti petunjuk → salin token.

## Langkah 1. Rapikan repo dan jalankan di laptop
```bash
git checkout -b feature/final            # atau branch-mu
cp .env.example .env                      # lalu edit .env (lihat di bawah)
docker compose up -d --build              # pertama kali ±5-10 menit
```
Isi `.env` minimal: `POSTGRES_PASSWORD`, `RO_PASSWORD` (huruf/angka saja), `SUMOPOD_API_KEY`.
Cek: buka http://localhost:8000/api/health → harus `{"status":"ok","agent":"real","database":true}`.
Coba tanyakan: "Berapa penerimaan uang yang masuk pada Oktober 2026?" → Rp545.000.
Pastikan `.env` TIDAK muncul di `git status` (sudah ada di `.gitignore`). Jangan pernah meng-commit key/token.

## Opsi A. URL publik dari laptop (Cloudflare Quick Tunnel)
1. Pasang cloudflared. Windows: `winget install --id Cloudflare.cloudflared`. macOS: `brew install cloudflared`.
2. Selama `docker compose` berjalan, di terminal lain: `cloudflared tunnel --url http://localhost:8000`
3. Salin alamat `https://xxxx.trycloudflare.com` dari output. Itu URL demo. Alamat berubah setiap tunnel dijalankan ulang.
4. Laptop harus tetap hidup, terhubung internet, dan tidak sleep (Pengaturan daya: "Tidak pernah tidur" saat dicolok). Ctrl+C menghentikan tunnel.

## Opsi B. Server gratis Oracle Cloud (selalu menyala)
Catatan: sejak Juni 2026 jatah Always Free Ampere A1 menjadi 2 OCPU / 12 GB (cukup untuk proyek ini). Syarat dan kapasitas dapat berubah, cek https://www.oracle.com/cloud/free/.
1. Daftar di oracle.com/cloud/free (perlu kartu debit/kredit untuk verifikasi; tidak ditagih selama memakai resource Always Free). Pilih home region terdekat.
2. Console → Compute → Instances → Create instance:
   - Image: **Ubuntu 24.04**; Shape: **VM.Standard.A1.Flex**, 2 OCPU / 12 GB (atau 1 OCPU / 6 GB cukup).
   - Networking: centang *Assign a public IPv4 address*. Add SSH keys → *Generate a key pair* → unduh private key. Create.
   - Bila muncul "Out of capacity", coba lagi nanti / pilih availability domain lain.
3. Sambung: `ssh -i kunci.key ubuntu@IP_PUBLIK` (Windows: PowerShell atau PuTTY).
4. Pasang Docker:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && exit        # login SSH lagi
   ```
5. Ambil kode: `git clone https://github.com/<org>/<repo>.git && cd <repo>` (repo private: gunakan Personal Access Token sebagai password).
6. Buat `.env` di server (`cp .env.example .env && nano .env`). Isi sama seperti di laptop.
7. `docker compose up -d --build`, lalu cek `curl localhost:8000/api/health`.
8. URL publik tanpa membuka port/firewall (pakai tunnel):
   ```bash
   curl -L -o cf.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb
   sudo dpkg -i cf.deb
   nohup cloudflared tunnel --url http://localhost:8000 > tunnel.log 2>&1 &
   grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' tunnel.log | head -1
   ```
   Bila server restart, jalankan ulang perintah `nohup ...` (URL baru). Untuk URL tetap diperlukan domain sendiri + named tunnel (opsional).

## Telegram (opsional, sesuai brief)
1. Di `.env`: `TELEGRAM_BOT_TOKEN=<token BotFather>` dan `COMPOSE_PROFILES=telegram`. Opsional: `TELEGRAM_ALLOWED_IDS=<chat id>,<chat id>` agar hanya akun tertentu yang bisa memakai (menghemat budget).
2. `docker compose up -d --build` → muncul container `bdl_telegram`. Buka bot di Telegram → `/start`.
3. Bot memakai long polling, jadi **tidak butuh URL publik**. Satu token hanya boleh dipolling satu proses: jangan menyalakan bot di laptop dan server bersamaan (error "Conflict").

## Checklist hari demo
- [ ] `/api/health` → `agent: real`, `database: true`
- [ ] Jalankan `python tests/runner.py` memakai key asli; simpan `tests/results.md` untuk laporan Bab 4
- [ ] Cek jawaban RAG terhadap PDF (halaman sesuai)
- [ ] Budget Sumopod (US$2) cukup; jangan sebar URL ke publik, matikan tunnel setelah demo (`Ctrl+C` / `pkill cloudflared`)
- [ ] Logo di `dashboard/frontend/public/logo-bdl.png` (lalu `docker compose up -d --build`)
- [ ] Siapkan cadangan: Opsi A di laptop bila server bermasalah

## Masalah umum
| Gejala | Solusi |
|---|---|
| `agent` = `stub` di /api/health | `docker compose logs dashboard`, cari error import; pastikan `requirements.txt` terpasang (build ulang) |
| Jawaban "API key..." | Isi `SUMOPOD_API_KEY` di `.env`, lalu `docker compose up -d` |
| `database: false` | `docker compose ps` (db harus *healthy*); password di `.env` harus sama dengan saat volume dibuat. Ubah password → `docker compose down -v` |
| Port 8000 terpakai | Ubah `APP_PORT` di `.env` |
| Memory agent hilang setelah restart | Normal bila Postgres tak terjangkau (fallback RAM); lihat log `[Memory]` |
