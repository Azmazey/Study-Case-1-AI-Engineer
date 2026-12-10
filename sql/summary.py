"""Ringkasan operasional lab (kartu, grafik, CSV) dari database. Dipakai dashboard dan bot Telegram.

Semua query read-only lewat execute_select(). Penerimaan kas hanya menghitung status 'diterima'.
"""
from __future__ import annotations

import csv
import io

from sql.text2sql import execute_select


def load_summary() -> dict:
    cards = execute_select(
        """
        SELECT
          (SELECT COUNT(*) FROM anggota WHERE status_anggota = 'aktif')              AS anggota_aktif,
          (SELECT COUNT(*) FROM kunjungan_lab)                                        AS total_kunjungan,
          (SELECT COUNT(DISTINCT anggota_id) FROM kunjungan_lab)                      AS pengunjung_unik,
          (SELECT COALESCE(SUM(nominal_bayar), 0) FROM pembayaran_kas
             WHERE status_pembayaran = 'diterima')                                    AS total_kas,
          (SELECT COUNT(*) FROM pembayaran_kas WHERE status_pembayaran = 'diterima')  AS transaksi_diterima,
          (SELECT MAX(check_in_at)::date FROM kunjungan_lab)                          AS data_hingga
        """
    )[0]
    return {
        "cards": cards,
        "visits_per_month": execute_select(
            "SELECT to_char(date_trunc('month', check_in_at), 'YYYY-MM') AS bulan, COUNT(*) AS nilai "
            "FROM kunjungan_lab GROUP BY 1 ORDER BY 1"
        ),
        "kas_per_month": execute_select(
            "SELECT to_char(date_trunc('month', dibayar_pada), 'YYYY-MM') AS bulan, SUM(nominal_bayar) AS nilai "
            "FROM pembayaran_kas WHERE status_pembayaran = 'diterima' GROUP BY 1 ORDER BY 1"
        ),
        "visits_per_purpose": execute_select(
            "SELECT tujuan AS label, COUNT(*) AS nilai FROM kunjungan_lab GROUP BY 1 ORDER BY 2 DESC"
        ),
    }


def summary_csv(data: dict) -> str:
    """Ringkasan bulanan: jumlah kunjungan dan penerimaan kas (waktu transaksi, status diterima)."""
    visits = {r["bulan"]: r["nilai"] for r in data["visits_per_month"]}
    kas = {r["bulan"]: r["nilai"] for r in data["kas_per_month"]}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["bulan", "jumlah_kunjungan", "penerimaan_kas_rp (waktu transaksi, status diterima)"])
    for m in sorted(set(visits) | set(kas)):
        w.writerow([m, visits.get(m, 0), kas.get(m, 0)])
    return buf.getvalue()


def _rp(n) -> str:
    return "Rp" + f"{int(n):,}".replace(",", ".")


def summary_text(data: dict) -> str:
    """Ringkasan singkat untuk chat (markdown ringan)."""
    c = data["cards"]
    lines = [
        "**Ringkasan Big Data Lab** (data dummy)",
        f"- Anggota aktif: **{c['anggota_aktif']}**",
        f"- Total kunjungan: **{c['total_kunjungan']}** oleh **{c['pengunjung_unik']}** pengunjung unik",
        f"- Penerimaan kas: **{_rp(c['total_kas'])}** dari **{c['transaksi_diterima']}** transaksi diterima",
        "",
        "**Per bulan** (kunjungan | penerimaan kas):",
    ]
    kas = {r["bulan"]: r["nilai"] for r in data["kas_per_month"]}
    for r in data["visits_per_month"]:
        lines.append(f"- {r['bulan']}: {r['nilai']} kunjungan | {_rp(kas.get(r['bulan'], 0))}")
    lines.append("\nKas hanya mencatat penerimaan, jadi tunggakan dan saldo tidak dapat ditentukan.")
    return "\n".join(lines)
