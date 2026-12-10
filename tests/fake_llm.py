"""Server LLM palsu kompatibel OpenAI untuk menguji seluruh rantai TANPA API key (Anggota B).

    python tests/fake_llm.py            # http://127.0.0.1:9009/v1
    # lalu di .env:  SUMOPOD_BASE_URL=http://127.0.0.1:9009/v1   SUMOPOD_API_KEY=fake

Hanya untuk menguji kabel antar komponen (router, SQL, RAG, memory, dashboard). Jawabannya berbasis aturan
sederhana, BUKAN ukuran kualitas model sebenarnya. Pengujian akhir tetap wajib memakai Sumopod asli.
"""
import hashlib
import json
import re
import sys

import uvicorn
from fastapi import FastAPI, Request

app = FastAPI()
RP = lambda n: "Rp" + f"{int(n):,}".replace(",", ".")  # noqa: E731

SQL_OKT_TRX = ("SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas WHERE status_pembayaran='diterima' "
               "AND dibayar_pada >= '2026-10-01' AND dibayar_pada < '2026-11-01'")
SQL_OKT_PERIODE = ("SELECT SUM(nominal_bayar) AS total_penerimaan FROM pembayaran_kas WHERE status_pembayaran='diterima' "
                   "AND periode_kas = '2026-10-01'")
SQL_BIMA = ("SELECT a.nama, COUNT(*) AS total_kunjungan, COUNT(k.check_out_at) AS kunjungan_selesai, "
            "SUM(EXTRACT(EPOCH FROM (k.check_out_at-k.check_in_at)))::bigint AS total_durasi_detik "
            "FROM kunjungan_lab k JOIN anggota a USING(anggota_id) WHERE a.kode_anggota='BDL-2026-028' "
            "AND k.check_in_at >= '2026-10-01' AND k.check_in_at < '2026-11-01' GROUP BY a.nama")
SQL_RINGKAS = ("SELECT (SELECT COUNT(*) FROM anggota WHERE status_anggota='aktif') AS anggota_aktif, "
               "(SELECT COUNT(*) FROM kunjungan_lab) AS total_kunjungan, "
               "(SELECT COUNT(DISTINCT anggota_id) FROM kunjungan_lab) AS pengunjung_unik")
SQL_KAS_ALL = ("SELECT SUM(nominal_bayar) AS total_penerimaan, COUNT(*) AS transaksi_diterima "
               "FROM pembayaran_kas WHERE status_pembayaran='diterima'")


def _text(msg) -> str:
    c = msg.get("content", "")
    return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c)


def _sql_plan(q: str) -> dict:
    ql = q.lower()
    if "bima" in ql:
        return {"sql": SQL_BIMA, "clarification": None, "unanswerable": None}
    if "budi" in ql:
        return {"sql": None, "clarification": "Ada beberapa anggota bernama Budi. Maksudmu yang mana?", "unanswerable": None}
    if "tunggakan" in ql or "saldo" in ql:
        return {"sql": None, "clarification": None, "unanswerable": "Data kas hanya mencatat penerimaan, jadi tunggakan/saldo tidak bisa ditentukan."}
    if "periode kas" in ql:
        return {"sql": SQL_OKT_PERIODE, "clarification": None, "unanswerable": None}
    if "keseluruhan" in ql or ("total" in ql and "kas" in ql):
        return {"sql": SQL_KAS_ALL, "clarification": None, "unanswerable": None}
    if "aktif" in ql or "pengunjung" in ql:
        return {"sql": SQL_RINGKAS, "clarification": None, "unanswerable": None}
    return {"sql": SQL_OKT_TRX, "clarification": None, "unanswerable": None}


def _fmt_answer(user: str) -> str:
    m = re.search(r"Hasil \(JSON\): (.*)$", user, re.S)
    rows = json.loads(m.group(1)) if m else []
    if not rows:
        return "Data tidak ditemukan untuk filter tersebut."
    r = rows[0]
    bits = []
    for k, v in r.items():
        if "durasi" in k and isinstance(v, int):
            bits.append(f"total durasi {v // 3600} jam {(v % 3600) // 60} menit")
        elif "total_penerimaan" in k:
            bits.append(f"total penerimaan {RP(v)}")
        else:
            bits.append(f"{k.replace('_', ' ')}: {v}")
    return "Berdasarkan data: " + "; ".join(bits) + "."


def _route(q: str) -> str:
    ql = q.lower()
    sql = re.search(r"kunjungan|kas\b|penerimaan|anggota aktif|durasi|pengunjung|transaksi|uang", ql)
    rag = re.search(r"\btak\b|belmawa|\brps\b|\bsop\b|panduan|ketentuan|kerja praktek|persyaratan|penggunaan ai", ql)
    if sql and rag:
        return "both"
    if sql:
        return "sql"
    if rag:
        return "rag"
    return "chat"


def _complete(messages: list) -> str:
    system, user = _text(messages[0]), _text(messages[-1])
    if system.startswith("Tugasmu menulis ulang"):
        q = re.search(r"Pertanyaan Terbaru User: (.*)$", user, re.S).group(1).strip()
        if "periode kas" in q.lower() and "oktober" in user.lower().split("pertanyaan terbaru")[0]:
            return "Berapa total penerimaan kas berdasarkan periode kas Oktober 2026?"
        return q
    if "Pecah menjadi dua pertanyaan" in system:
        m = re.split(r"\s+dan\s+(?=jelaskan|bagaimana)", user, maxsplit=1, flags=re.I)
        return json.dumps({"sql_question": m[0], "rag_question": m[1] if len(m) > 1 else user})
    if "Klasifikasikan pertanyaan" in system:
        return json.dumps({"route": _route(user)})
    if "ahli PostgreSQL" in system:
        return json.dumps(_sql_plan(user.split("Pertanyaan:", 1)[1]))
    if system.startswith("Kamu menyusun jawaban akhir"):
        return _fmt_answer(user)
    if "asisten dokumen" in system:
        return "TIDAK_DITEMUKAN" if "gpu" in user.lower() else "Ketentuan sesuai dokumen: perlu konfirmasi dan persetujuan dosen terlebih dahulu [1]."
    if "Telkom University & Big Data Assistant" in system:
        if "Data Hasil" in user:
            sqlm = re.search(r"'answer': '(.*?)', 'sql'", user, re.S)
            ragm = re.search(r"Data Hasil Dokumen \(RAG\):\n\{'answer': '(.*?)', 'sources'", user, re.S)
            parts = [x.group(1).replace("\\n", "\n") for x in (sqlm, ragm) if x]
            return "\n\n".join(parts) or "Ringkasan tersedia."
        return "Halo! Aku asisten Big Data Lab. Tanyakan panduan kampus atau data lab ya."
    return "ok"


@app.post("/v1/chat/completions")
async def chat(req: Request):
    body = await req.json()
    text = _complete(body["messages"])
    return {"id": "fake", "object": "chat.completion", "created": 0, "model": body.get("model", "fake"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def _vec(x) -> list[float]:
    toks = [str(t) for t in x] if isinstance(x, list) else re.findall(r"\w+", str(x).lower())
    v = [0.0] * 1536
    for t in toks:
        v[int(hashlib.md5(t.encode()).hexdigest(), 16) % 1536] += 1.0
    n = sum(a * a for a in v) ** 0.5 or 1.0
    return [a / n for a in v]


@app.post("/v1/embeddings")
async def emb(req: Request):
    body = await req.json()
    inp = body["input"]
    items = [inp] if isinstance(inp, str) or (inp and isinstance(inp[0], int)) else inp
    return {"object": "list", "model": body.get("model", "fake"), "usage": {"prompt_tokens": 1, "total_tokens": 1},
            "data": [{"object": "embedding", "index": i, "embedding": _vec(x)} for i, x in enumerate(items)]}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 9009, log_level="warning")
