"""Uji komponen RAG (Anggota A).

- Uji offline: format sitasi & deteksi "tidak ditemukan" (tanpa API, gratis).
- Uji integrasi: memanggil Sumopod (butuh .env + index). Otomatis dilewati jika belum siap.
  Biaya seluruh uji integrasi kurang dari US$0,001.

Jalankan dari root repo:
    python -m pytest tests/test_rag.py -v
"""
import pytest

from rag import config
from rag.retriever import ContextBlock, finalize_answer, rag_search

BLOCKS = [
    ContextBlock("TELU-013", "TELU-013-Pedoman-TAK.pdf", 9, "isi halaman 9"),
    ContextBlock("TELU-013", "TELU-013-Pedoman-TAK.pdf", 10, "awal halaman 10", note="potongan awal halaman"),
    ContextBlock("TELU-010", "TELU-010-Panduan-AI.pdf", 39, "isi halaman 39"),
]


# ---------- uji offline ----------

def test_penanda_sumber_diganti_dokumen_dan_halaman():
    out = finalize_answer("Juara 1 nasional bernilai 25 [1]. Peserta regional bernilai 2 [2][1].", BLOCKS)
    assert "bernilai 25 [TELU-013 hlm. 9]." in out["answer"]
    assert "[TELU-013 hlm. 10; TELU-013 hlm. 9]" in out["answer"]
    assert out["sources"] == [
        {"file": "TELU-013-Pedoman-TAK.pdf", "page": 9},
        {"file": "TELU-013-Pedoman-TAK.pdf", "page": 10},
    ]
    assert "Sumber:" in out["answer"]


def test_jawaban_tidak_ditemukan():
    assert finalize_answer("TIDAK_DITEMUKAN", BLOCKS) == {"found": False}
    assert finalize_answer("  ", BLOCKS) == {"found": False}


def test_nomor_sumber_di_luar_jangkauan_diabaikan():
    out = finalize_answer("Mahasiswa perlu persetujuan dosen [3][9].", BLOCKS)
    assert "[TELU-010 hlm. 39]" in out["answer"]
    assert out["sources"] == [{"file": "TELU-010-Panduan-AI.pdf", "page": 39}]


def test_tanpa_penanda_merujuk_halaman_teratas():
    out = finalize_answer("Jawaban tanpa penanda.", BLOCKS)
    assert out["sources"] == [{"file": "TELU-013-Pedoman-TAK.pdf", "page": 9}]


def test_pertanyaan_kosong_tidak_melempar_error():
    assert rag_search("   ")["found"] is False


# ---------- uji integrasi (memanggil Sumopod) ----------

READY = bool(config.SUMOPOD_API_KEY) and (config.INDEX_DIR / "manifest.json").exists()
integration = pytest.mark.skipif(not READY, reason="butuh SUMOPOD_API_KEY di .env dan index (python -m rag.ingest)")


def _pages(result: dict, doc_id: str) -> set[int]:
    return {s["page"] for s in result.get("sources", []) if s["file"].startswith(doc_id)}


@integration
def test_rag_tak_kompetisi_belmawa():
    result = rag_search("Berapa TAK yang didapat dari perlombaan belmawa?")
    assert "answer" in result, result
    assert 9 in _pages(result, "TELU-013"), result


@integration
def test_rag_penggunaan_ai_jika_rps_belum_mengatur():
    result = rag_search("Bagaimana ketentuan penggunaan AI oleh mahasiswa jika RPS belum mengaturnya?")
    assert 39 in _pages(result, "TELU-010"), result


@integration
def test_rag_bobot_penilaian_kp_sains_data():
    result = rag_search("Berapa bobot nilai pembimbing lapangan dan pembimbing akademik untuk KP prodi S1 Sains Data?")
    assert _pages(result, "FIF-KP-002") & {20, 21}, result
    assert "40" in result["answer"] and "60" in result["answer"], result


@integration
def test_rag_profil_big_data_lab():
    result = rag_search("Di mana lokasi Big Data Lab dan siapa dosen pembinanya?")
    assert _pages(result, "BDL-001"), result
    assert "TULT 0620" in result["answer"], result


@integration
def test_rag_tidak_ditemukan_sop_gpu():
    assert rag_search("Apa SOP peminjaman GPU Big Data Lab?") == {"found": False}
