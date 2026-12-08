"""Tes Anggota B. Jalankan: pytest tests/test_b.py -v
Bagian guard tidak butuh database/LLM. Bagian dataset butuh DB aktif (docker compose up -d db).
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from sql.text2sql import execute_select, validate_sql  # noqa: E402


# ---------- guard SELECT ----------
@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM anggota",
    "select * from kunjungan_lab where check_in_at >= '2026-10-01';",
    "WITH x AS (SELECT 1) SELECT * FROM x",
    "SELECT * FROM anggota WHERE catatan ILIKE '%update%'",  # kata di dalam string aman
])
def test_validate_accepts(sql):
    assert validate_sql(sql)[0] is True


@pytest.mark.parametrize("sql", [
    "DROP TABLE anggota",
    "DELETE FROM anggota",
    "UPDATE anggota SET nama='x'",
    "INSERT INTO anggota(nama) VALUES ('x')",
    "SELECT 1; DROP TABLE anggota",
    "SELECT pg_sleep(10)",
    "SELECT * FROM information_schema.tables",
    "SELECT * INTO baru FROM anggota",
    "TRUNCATE kunjungan_lab",
    "",
])
def test_validate_rejects(sql):
    assert validate_sql(sql)[0] is False


# ---------- angka dataset ----------
def _db_ready():
    try:
        execute_select("SELECT 1")
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _db_ready(), reason="Database belum jalan / DATABASE_URL belum diisi")


@needs_db
def test_counts():
    r = execute_select("""
        SELECT (SELECT COUNT(*) FROM anggota WHERE status_anggota='aktif') AS aktif,
               (SELECT COUNT(*) FROM kunjungan_lab) AS kunjungan,
               (SELECT COUNT(DISTINCT anggota_id) FROM kunjungan_lab) AS unik""")[0]
    assert (r["aktif"], r["kunjungan"], r["unik"]) == (28, 240, 28)


@needs_db
def test_kas_total():
    r = execute_select("""SELECT SUM(nominal_bayar) AS total, COUNT(*) AS n
                          FROM pembayaran_kas WHERE status_pembayaran='diterima'""")[0]
    assert r["total"] == 2255000 and r["n"] == 101


@needs_db
def test_kas_oktober_dua_cara():
    waktu = execute_select("""SELECT SUM(nominal_bayar) AS t FROM pembayaran_kas
        WHERE status_pembayaran='diterima' AND dibayar_pada >= '2026-10-01' AND dibayar_pada < '2026-11-01'""")[0]["t"]
    periode = execute_select("""SELECT SUM(nominal_bayar) AS t FROM pembayaran_kas
        WHERE status_pembayaran='diterima' AND periode_kas = '2026-10-01'""")[0]["t"]
    assert (waktu, periode) == (545000, 540000)


@needs_db
def test_bima_oktober():
    r = execute_select("""SELECT COUNT(*) AS n, SUM(EXTRACT(EPOCH FROM check_out_at-check_in_at))::int AS detik
        FROM kunjungan_lab k JOIN anggota a USING (anggota_id)
        WHERE a.kode_anggota='BDL-2026-028' AND check_in_at >= '2026-10-01' AND check_in_at < '2026-11-01'""")[0]
    assert (r["n"], r["detik"]) == (1, 10800)


@needs_db
def test_readonly_enforced():
    with pytest.raises(Exception):
        execute_select("DELETE FROM anggota")
