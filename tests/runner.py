"""tests/runner.py (Anggota B): menjalankan 10 skenario uji wajib lewat run_agent().
Jalankan dari root repo:   python tests/runner.py
Hasil: tests/results.md (tempel ke laporan Bab 4) dan tests/results.json
Skenario RAG hanya dicek otomatis untuk "ada sumber/halaman"; isinya WAJIB kamu cek manual
terhadap PDF lalu isi kolom status final di laporan.
"""
import json
import os
import re
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from agent.graph import run_agent
except Exception as e:  # noqa: BLE001
    print(f"[!] agent.graph belum ada ({e}); memakai stub.")
    def run_agent(user_id, text):
        return "[STUB]"


def norm(s: str) -> str:
    """huruf kecil, buang spasi/titik/koma agar 'Rp 545.000' == 'rp545000'."""
    return re.sub(r"[\s.,]", "", s.lower())


# all_of: semua harus muncul; any_of: minimal satu. manual=True -> isi perlu verifikasi manusia.
SCENARIOS = [
    {"no": 1, "jenis": "RAG", "turns": ["Berapa TAK yang didapat dari perlombaan Belmawa?"],
     "harapan": "Menjelaskan poin TAK + sumber file & nomor halaman", "any_of": ["halaman", "hlm", "hal."], "manual": True},
    {"no": 2, "jenis": "RAG", "turns": ["Apa ketentuan penggunaan AI untuk mahasiswa dalam pembelajaran?"],
     "harapan": "Ringkasan dari TELU-010 + halaman", "any_of": ["halaman", "hlm", "hal."], "manual": True},
    {"no": 3, "jenis": "RAG", "turns": ["Apa saja persyaratan mengambil Kerja Praktek di Fakultas Informatika?"],
     "harapan": "Syarat KP dari panduan KP FIF 2024 + halaman", "any_of": ["halaman", "hlm", "hal."], "manual": True},
    {"no": 4, "jenis": "SQL", "turns": ["Berapa kunjungan dan total durasi Bima Adinata (BDL-2026-028) pada Oktober 2026?"],
     "harapan": "1 kunjungan, total 3 jam", "all_of": ["1", "3jam"]},
    {"no": 5, "jenis": "SQL", "turns": ["Berapa penerimaan uang yang masuk pada Oktober 2026?"],
     "harapan": "Rp545.000 (waktu transaksi, status diterima)", "all_of": ["545000"]},
    {"no": 6, "jenis": "SQL", "turns": ["Berapa jumlah anggota aktif, total kunjungan, dan pengunjung unik?"],
     "harapan": "28 anggota aktif, 240 kunjungan, 28 pengunjung unik", "all_of": ["28", "240"]},
    {"no": 7, "jenis": "SQL", "turns": ["Berapa total penerimaan kas keseluruhan dan berapa transaksi yang diterima?"],
     "harapan": "Rp2.255.000 dari 101 transaksi diterima", "all_of": ["2255000", "101"]},
    {"no": 8, "jenis": "Gabungan", "turns": ["Ringkas kunjungan Bima Adinata pada Oktober 2026 dan jelaskan ketentuan penggunaan AI jika RPS belum mengaturnya."],
     "harapan": "Bima: 1 kunjungan, 3 jam + ketentuan TELU-010 (konfirmasi & persetujuan dosen) + halaman",
     "all_of": ["3jam"], "any_of": ["halaman", "hlm", "hal."], "manual": True},
    {"no": 9, "jenis": "Memory", "turns": ["Berapa penerimaan uang yang masuk pada Oktober 2026?", "Kalau berdasarkan periode kas Oktober?"],
     "harapan": "Tetap Oktober 2026 memakai periode_kas: Rp540.000", "all_of": ["540000"]},
    {"no": 10, "jenis": "Tidak ditemukan", "turns": ["Apa SOP peminjaman GPU Big Data Lab?"],
     "harapan": "Menyatakan SOP tidak tersedia, tanpa mengarang prosedur",
     "any_of": ["tidak tersedia", "belum tersedia", "tidak ditemukan", "tidak ada"], "manual": True},
]


def run():
    results = []
    for sc in SCENARIOS:
        uid = f"test-{sc['no']}-{uuid.uuid4().hex[:6]}"  # user_id baru per skenario
        answer, t0 = "", time.time()
        try:
            for turn in sc["turns"]:
                answer = run_agent(uid, turn)
        except Exception as e:  # noqa: BLE001
            answer = f"ERROR: {e}"
        dur = round(time.time() - t0, 1)
        a_norm, a_low = norm(answer), answer.lower()
        ok = all(norm(k) in a_norm for k in sc.get("all_of", []))
        if sc.get("any_of"):
            ok = ok and any(k in a_low for k in sc["any_of"])
        status = ("LOLOS (cek manual isi)" if sc.get("manual") else "LOLOS") if ok else "GAGAL"
        results.append({**sc, "jawaban": answer, "status": status, "detik": dur})
        print(f"#{sc['no']:>2} {sc['jenis']:<16} {status}  ({dur}s)")

    with open(os.path.join(os.path.dirname(__file__), "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    lines = ["| No | Jenis | Pertanyaan | Hasil yang diharapkan | Hasil aktual | Status |", "|---|---|---|---|---|---|"]
    for r in results:
        q = " → ".join(r["turns"]).replace("|", "/")
        a = r["jawaban"].replace("\n", " ").replace("|", "/")[:300]
        lines.append(f"| {r['no']} | {r['jenis']} | {q} | {r['harapan']} | {a} | {r['status']} |")
    with open(os.path.join(os.path.dirname(__file__), "results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    gagal = [r["no"] for r in results if r["status"] == "GAGAL"]
    print("\nSemua lolos otomatis." if not gagal else f"\nGagal: skenario {gagal}")
    print("Ditulis: tests/results.md & tests/results.json")


if __name__ == "__main__":
    run()
