"""Stub sementara untuk rag_search() dan sql_query() sesuai panduan dokumen Study Case 1."""


def rag_search(query: str) -> dict:
    """Meniru output kontrak rag/retriever.py sesuai daftar dokumen & halaman PDF asli."""
    q = query.lower()

    if "gpu" in q or "sop" in q:
        return {"found": False}

    if "ai" in q or "rps" in q:
        return {
            "answer": (
                "Jika RPS belum mengatur penggunaan AI, mahasiswa perlu mengonfirmasi dan memperoleh "
                "persetujuan dosen pengampu terlebih dahulu [TELU-010 hlm. 39].\n\n"
                "Sumber:\n"
                "- TELU-010 Panduan Penggunaan AI untuk Pembelajaran dan Pengajaran v1.0, halaman PDF 39"
            ),
            "sources": [
                {
                    "file": "TELU-010-Panduan-Penggunaan-AI-untuk-Pembelajaran-dan-Pengajaran-v1-0.pdf",
                    "page": 39,
                }
            ],
        }

    if "profil" in q or "kegiatan" in q or "big data lab" in q or "study group" in q:
        return {
            "answer": (
                "Big Data Laboratory menjalankan kegiatan riset dan study group di bidang AI Engineering, "
                "Data Engineering, serta Data Analytics and Business Intelligence [BDL-001 hlm. 4].\n\n"
                "Sumber:\n"
                "- BDL-001 Panduan Profil dan Kegiatan Big Data Laboratory, halaman PDF 4"
            ),
            "sources": [
                {
                    "file": "BDL-001-Panduan-Profil-dan-Kegiatan-Big-Data-Laboratory.pdf",
                    "page": 4,
                }
            ],
        }

    if "aplikasi tak" in q or "input tak" in q or "manual tak" in q:
        return {
            "answer": (
                "Pengajuan dan pencatatan kegiatan pada aplikasi TAK dilakukan mengikuti alur pada "
                "manual penggunaan aplikasi TAK [TELU-014 hlm. 6].\n\n"
                "Sumber:\n"
                "- TELU-014 Manual Aplikasi TAK, halaman PDF 6"
            ),
            "sources": [
                {
                    "file": "TELU-014-Manual-Aplikasi-TAK.pdf",
                    "page": 6,
                }
            ],
        }

    if "kp" in q or "kerja praktek" in q:
        return {
            "answer": (
                "Pelaksanaan Kerja Praktek Program Studi Sarjana Fakultas Informatika mengikuti ketentuan "
                "persyaratan SKS dan pembimbingan pada pedoman KP FIF [FIF-KP-002 hlm. 12].\n\n"
                "Sumber:\n"
                "- FIF-KP-002 Panduan Pelaksanaan Kerja Praktek Program Studi Sarjana Fakultas Informatika 2024, halaman PDF 12"
            ),
            "sources": [
                {
                    "file": "FIF-KP-002-Panduan-Pelaksanaan-Kerja-Praktek-Program-Studi-Sarjana-Fakultas-Informatika-2024.pdf",
                    "page": 12,
                }
            ],
        }

    return {
        "answer": (
            "Perolehan poin TAK perlombaan Belmawa tingkat nasional ditentukan berdasarkan kategori "
            "kejuaraan dalam pedoman kemahasiswaan [TELU-013 hlm. 9].\n\n"
            "Sumber:\n"
            "- TELU-013 Pedoman Transkrip Aktivitas Kemahasiswaan (TAK) 2022, halaman PDF 9"
        ),
        "sources": [
            {
                "file": "TELU-013-Pedoman-Transkrip-Aktivitas-Kemahasiswaan-TAK-2022.pdf",
                "page": 9,
            }
        ],
    }


def sql_query(question: str) -> dict:
    """Meniru output kontrak sql/text2sql.py milik Anggota B."""
    q = question.lower()

    if "bima" in q:
        return {
            "answer": "Bima Adinata melakukan 1 kunjungan selesai pada Oktober 2026 dengan total durasi 3 jam.",
            "sql": (
                "SELECT COUNT(*) AS total_kunjungan, "
                "SUM(EXTRACT(EPOCH FROM (check_out_at - check_in_at)))::bigint AS total_detik "
                "FROM kunjungan_lab k JOIN anggota a ON k.anggota_id = a.anggota_id "
                "WHERE a.nama ILIKE '%Bima Adinata%' "
                "AND k.check_in_at >= '2026-10-01' AND k.check_in_at < '2026-11-01'"
            ),
            "rows": [{"nama": "Bima Adinata", "total_kunjungan": 1, "total_detik": 10800}],
        }

    if "periode" in q:
        return {
            "answer": "Total penerimaan kas berdasarkan periode_kas Oktober 2026 yang berstatus diterima adalah Rp540.000.",
            "sql": (
                "SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas "
                "WHERE periode_kas = '2026-10-01' AND status_pembayaran = 'diterima'"
            ),
            "rows": [{"total_penerimaan": 540000}],
        }

    return {
        "answer": "Total penerimaan uang yang masuk pada Oktober 2026 berdasarkan waktu transaksi berstatus diterima adalah Rp545.000.",
        "sql": (
            "SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas "
            "WHERE dibayar_pada >= '2026-10-01' AND dibayar_pada < '2026-11-01' "
            "AND status_pembayaran = 'diterima'"
        ),
        "rows": [{"total_penerimaan": 545000}],
    }