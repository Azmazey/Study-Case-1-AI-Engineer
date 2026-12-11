"""sql/text2sql.py  (Anggota B)

Menyediakan sql_query(question) sesuai interface tim:
  sukses       -> {"answer": str, "sql": str, "rows": list}
  perlu klarif -> {"needs_clarification": str}
Fungsi tidak pernah melempar error ke pemanggil.

Pertanyaan yang masuk HARUS sudah mandiri (kalimat lanjutan seperti
"kalau berdasarkan periode kas?" diubah Agent C menjadi pertanyaan lengkap
sebelum memanggil fungsi ini).
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import os
import re
from functools import lru_cache

import psycopg
from psycopg.rows import dict_row

MAX_ROWS = 200

# ----------------------------------------------------------------------------
# 1. Koneksi & eksekusi (read-only)
# ----------------------------------------------------------------------------


def _db_url() -> str:
    return os.getenv("DATABASE_URL_RO") or os.getenv("DATABASE_URL") or ""


def _jsonable(v):
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, dt.timedelta):
        return int(v.total_seconds())  # detik
    return v


def execute_select(sql: str) -> list[dict]:
    """Jalankan SELECT dalam transaksi READ ONLY. Melempar error bila gagal."""
    with psycopg.connect(_db_url(), row_factory=dict_row) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO bigdata_lab, public")
            cur.execute("SET LOCAL TIME ZONE 'Asia/Jakarta'")
            cur.execute("SET LOCAL statement_timeout = '5s'")
            cur.execute(sql)
            rows = cur.fetchall()
    return [{k: _jsonable(v) for k, v in r.items()} for r in rows]


# ----------------------------------------------------------------------------
# 2. Guard: hanya satu statement SELECT
# ----------------------------------------------------------------------------

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|call|"
    r"execute|merge|vacuum|analyze|reindex|listen|notify|lock|set|reset|show|do|into)\b",
    re.IGNORECASE,
)
_FORBIDDEN_FUNCS = re.compile(
    r"\b(pg_\w+|information_schema|current_setting|set_config|dblink|lo_\w+)\b",
    re.IGNORECASE,
)


def validate_sql(sql: str) -> tuple[bool, str]:
    """Return (True, sql_bersih) atau (False, alasan)."""
    if not sql or not sql.strip():
        return False, "SQL kosong."
    s = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)  # komentar blok
    s = re.sub(r"--[^\n]*", " ", s)  # komentar baris
    s = s.strip().rstrip(";").strip()
    if ";" in s:
        return False, "Hanya satu statement yang diizinkan."
    # buang isi string literal agar kata di dalam teks tidak ikut terdeteksi
    probe = re.sub(r"'(?:[^']|'')*'", "''", s)
    if not re.match(r"^(select|with)\b", probe, re.IGNORECASE):
        return False, "Hanya query SELECT yang diizinkan."
    if _FORBIDDEN.search(probe):
        return False, "Query mengandung perintah yang tidak diizinkan."
    if _FORBIDDEN_FUNCS.search(probe):
        return False, "Query mengakses objek sistem yang tidak diizinkan."
    return True, s


def _with_limit(sql: str) -> str:
    return f"SELECT * FROM ({sql}) AS hasil LIMIT {MAX_ROWS}"


# ----------------------------------------------------------------------------
# 3. Prompt
# ----------------------------------------------------------------------------

SCHEMA_DOC = """
Skema PostgreSQL `bigdata_lab` (3 tabel saja):

anggota(anggota_id PK, kode_anggota UK, nim UK, nama, jenis_keanggotaan
  ['aslab','senior_member','study_group_member'], study_group
  ['AI Engineering','Data Engineering','Data Analytics and Business Intelligence'] atau NULL,
  program_studi, angkatan, tanggal_bergabung, status_anggota ['aktif','nonaktif'],
  tanggal_nonaktif, email, telegram_user_id, role_akses)

kunjungan_lab(kunjungan_id PK, anggota_id FK, check_in_at timestamptz,
  check_out_at timestamptz NULL, tujuan ['study_group','proyek','riset','rapat',
  'belajar_mandiri','administrasi_lab'], area_lab ['area_utama','area_diskusi'],
  metode_check_in ['qr','manual'], metode_check_out ['qr','manual'] NULL, catatan)

pembayaran_kas(pembayaran_id PK, anggota_id FK, periode_kas date (selalu tanggal 1),
  dibayar_pada timestamptz, nominal_bayar numeric, metode_pembayaran
  ['tunai','transfer','qris'], status_pembayaran ['diterima','dibatalkan'],
  referensi_transaksi UK, catatan)
"""

RULES = """
ATURAN WAJIB:
1. Hanya hasilkan SATU query SELECT (boleh WITH). Jangan ubah data.
2. Zona waktu sesi sudah Asia/Jakarta. Rentang bulan ditulis setengah terbuka,
   mis. Oktober 2026: >= '2026-10-01' AND < '2026-11-01'.
3. "Penerimaan kas / uang masuk" = HANYA status_pembayaran = 'diterima'. Transaksi
   'dibatalkan' tidak pernah dihitung.
   - Default pengelompokan waktu = dibayar_pada (waktu transaksi).
   - Gunakan periode_kas HANYA bila pengguna menyebut "periode" / "periode kas".
4. Kunjungan dikelompokkan berdasarkan check_in_at.
   - Durasi = check_out_at - check_in_at, hanya untuk baris yang check_out_at-nya terisi.
   - check_out_at NULL = check-out belum tercatat, BUKAN bukti masih di lab.
   - Untuk pertanyaan durasi, kembalikan juga jumlah kunjungan total dan jumlah
     kunjungan selesai, durasi dalam detik: EXTRACT(EPOCH FROM ...)::bigint.
5. Tidak ada data tagihan/pengeluaran, jadi JANGAN menentukan tunggakan, lunas, atau
   saldo. Untuk pertanyaan seperti itu isi "unanswerable".
6. Anggota dicari lewat kode_anggota atau nama (ILIKE). Daftar anggota ada di bawah.
   Jika nama cocok dengan LEBIH DARI SATU anggota, atau anggota yang dimaksud tidak
   jelas / tidak ada di daftar, isi "clarification" (jangan menebak).
   Kode anggota yang benar berformat BDL-2024-001 / BDL-2026-016, bukan BDL-D028.
   Bila pengguna menulis kode yang tidak ada tetapi namanya jelas, pakai nama.
7. "Anggota aktif" = status_anggota = 'aktif'. "Pengunjung unik" = COUNT(DISTINCT anggota_id).
8. Data berakhir pada snapshot 2026-11-15 (periode Agustus sampai 14 November 2026).
   Jangan menebak tanggal hari ini; bila pengguna menyebut "bulan ini" anggap
   November 2026.
9. Beri alias kolom yang jelas (mis. total_kunjungan, total_nominal).
10. Pertanyaan di luar data (bukan soal anggota/kunjungan/kas) -> "unanswerable".

FORMAT KELUARAN: JSON saja, tanpa teks lain, dengan tepat satu kunci terisi:
{"sql": "...", "clarification": null, "unanswerable": null}
"""

ANSWER_PROMPT = """Kamu menyusun jawaban akhir dalam Bahasa Indonesia yang singkat dan jelas
berdasarkan hasil query database. Aturan:
- Gunakan HANYA angka dari hasil query. Jangan mengarang atau menghitung ulang di luar data.
- Rupiah ditulis seperti Rp545.000 (titik sebagai pemisah ribuan).
- Durasi (detik) ubah ke format "X jam Y menit".
- Sebutkan dasar perhitungan bila relevan (mis. berdasarkan waktu transaksi
  dibayar_pada berstatus diterima, atau berdasarkan periode_kas).
- Bila ada kunjungan tanpa check-out, jelaskan bahwa check-out belum tercatat.
- Bila hasil kosong, katakan data tidak ditemukan untuk filter tersebut.
"""


@lru_cache(maxsize=1)
def _member_list() -> str:
    rows = execute_select(
        "SELECT kode_anggota, nama, jenis_keanggotaan, status_anggota "
        "FROM anggota ORDER BY anggota_id"
    )
    return "\n".join(
        f"- {r['kode_anggota']} | {r['nama']} | {r['jenis_keanggotaan']} | {r['status_anggota']}"
        for r in rows
    )


# ----------------------------------------------------------------------------
# 4. LLM
# ----------------------------------------------------------------------------


# Model reasoning (mis. glm-5.3-flash) memakai sebagian jatah token untuk "berpikir". Jatah terlalu kecil membuat
# isi jawaban KOSONG (penyebab error "Expecting value: line 1 column 1"). Beri ruang cukup + coba ulang.
PLAN_TOKENS = 2500
ANSWER_TOKENS = 1500
MAX_ATTEMPTS = 3


def _llm(max_tokens: int = PLAN_TOKENS):
    """Chat model sumopod (kompatibel OpenAI). Konfigurasi dari .env."""
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        api_key=os.environ["SUMOPOD_API_KEY"],
        base_url=os.getenv("SUMOPOD_BASE_URL") or "https://ai.sumopod.com/v1",
        model=os.getenv("SUMOPOD_CHAT_MODEL") or "glm-5.3-flash",
        temperature=0,
        max_tokens=max_tokens,  # hemat anggaran US$2 per kelompok
    )


def _ask(system: str, user: str, max_tokens: int = PLAN_TOKENS) -> str:
    out = _llm(max_tokens).invoke([("system", system), ("human", user)])
    c = out.content
    if isinstance(c, list):  # beberapa model mengembalikan daftar potongan
        c = " ".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)
    text = c if isinstance(c, str) else str(c)
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()  # blok "thinking" dibuang


def _parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _generate_sql(question: str, feedback: str = "") -> dict:
    system = (
        "Kamu adalah ahli PostgreSQL untuk database operasional Big Data Laboratory.\n"
        + SCHEMA_DOC
        + RULES
        + "\nDAFTAR ANGGOTA (kode | nama | jenis | status):\n"
        + _member_list()
    )
    user = f"Pertanyaan: {question}"
    if feedback:
        user += f"\n\nPercobaan sebelumnya gagal: {feedback}\nPerbaiki query-nya."
    return _parse_json(_ask(system, user))


def _fallback_answer(rows: list[dict]) -> str:
    if not rows:
        return "Data tidak ditemukan untuk pertanyaan tersebut."
    return "Hasil query: " + json.dumps(rows[:10], ensure_ascii=False, default=str)


# ----------------------------------------------------------------------------
# 5. Fungsi publik
# ----------------------------------------------------------------------------


def sql_query(question: str) -> dict:
    try:
        if not question or not question.strip():
            return {"answer": "Pertanyaan kosong. Silakan tulis pertanyaan tentang data lab.", "sql": "", "rows": []}
        if not _db_url():
            return {"answer": "Database belum dikonfigurasi (DATABASE_URL_RO belum diisi).", "sql": "", "rows": []}

        sql, rows, feedback = "", [], ""
        for attempt in range(MAX_ATTEMPTS):  # percobaan ulang otomatis (JSON kosong/salah, SQL tidak valid, error DB)
            try:
                plan = _generate_sql(question, feedback)
            except ValueError:  # termasuk json.JSONDecodeError: keluaran kosong / bukan JSON
                feedback = "Keluaran sebelumnya kosong atau bukan JSON valid. Balas HANYA satu objek JSON sesuai format."
                sql = ""
                continue
            if plan.get("clarification"):
                return {"needs_clarification": str(plan["clarification"])}
            if plan.get("unanswerable"):
                return {"answer": str(plan["unanswerable"]), "sql": "", "rows": []}
            ok, cleaned = validate_sql(plan.get("sql") or "")
            if not ok:
                feedback = cleaned
                continue
            sql = cleaned
            try:
                rows = execute_select(_with_limit(sql))
                feedback = ""
                break
            except Exception as e:  # noqa: BLE001
                feedback = f"Error database: {str(e)[:200]}"
        if feedback:
            return {
                "answer": "Maaf, aku belum berhasil menyusun query yang valid untuk pertanyaan itu. "
                "Coba tulis ulang dengan lebih spesifik (nama/kode anggota atau periode).",
                "sql": sql,
                "rows": [],
            }

        try:
            payload = json.dumps(rows[:50], ensure_ascii=False, default=str)
            answer = _ask(
                ANSWER_PROMPT,
                f"Pertanyaan: {question}\nSQL: {sql}\nHasil (JSON): {payload}",
                max_tokens=ANSWER_TOKENS,
            ).strip()
            if not answer:  # model reasoning kadang menghabiskan token tanpa jawaban
                answer = _fallback_answer(rows)
        except Exception:  # noqa: BLE001
            answer = _fallback_answer(rows)
        return {"answer": answer, "sql": sql, "rows": rows}
    except Exception as e:  # noqa: BLE001
        return {"answer": f"Maaf, terjadi kesalahan saat mengakses data lab: {str(e)[:150]}", "sql": "", "rows": []}


if __name__ == "__main__":
    import sys

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    q = " ".join(sys.argv[1:]) or "Berapa penerimaan uang yang masuk pada Oktober 2026?"
    print(json.dumps(sql_query(q), ensure_ascii=False, indent=2))
