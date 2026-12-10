"""Tes bot Telegram dengan objek Update palsu (tidak menghubungi server Telegram).
Jalankan: pytest tests/test_telegram.py -v
"""
import asyncio
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

pytest.importorskip("telegram")

from telegram.error import BadRequest  # noqa: E402

import telegram_bot.bot as bot  # noqa: E402
from telegram_bot.formatting import split_message, to_html  # noqa: E402


def make_update(text="halo", chat_id=111, chat_type="private", reply_to=None):
    msg = SimpleNamespace(text=text, reply_text=AsyncMock(), reply_document=AsyncMock(), reply_to_message=reply_to)
    return SimpleNamespace(message=msg, effective_chat=SimpleNamespace(id=chat_id, type=chat_type))


def make_ctx(username="bdl_bot"):
    return SimpleNamespace(bot=SimpleNamespace(username=username, id=999, send_chat_action=AsyncMock()))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_ALLOWED_IDS", raising=False)
    bot._locks.clear()


# ---------- format ----------
def test_format_html_aman_dan_tabel_monospace():
    out = to_html("**Total** <script> & ok\n- satu\n| a | b |\n|---|---|\n| 1 | 22 |")
    assert "<b>Total</b>" in out and "&lt;script&gt;" in out and "&amp;" in out and "• satu" in out
    assert "<pre>a  b\n1  22</pre>" in out


def test_split_message_menjaga_batas_dan_isi():
    text = "\n\n".join(f"Paragraf {i} " + "x" * 900 for i in range(10))
    chunks = split_message(text, limit=2000)
    assert all(len(c) <= 2000 for c in chunks) and len(chunks) > 1
    assert "Paragraf 0" in chunks[0] and "Paragraf 9" in chunks[-1]


def test_split_message_baris_tunggal_sangat_panjang():
    chunks = split_message("y" * 9000, limit=3500)
    assert all(len(c) <= 3500 for c in chunks) and "".join(chunks) == "y" * 9000


# ---------- handler ----------
def test_pesan_biasa_memanggil_agent_dengan_user_id_per_chat(monkeypatch):
    calls = []
    monkeypatch.setattr(bot, "run_agent", lambda uid, text: calls.append((uid, text)) or "Jawaban **tebal** [TELU-010 hlm. 39]")
    u, c = make_update("Apa aturan AI?", chat_id=42), make_ctx()
    asyncio.run(bot.on_text(u, c))
    assert calls == [("tg_42", "Apa aturan AI?")]
    sent = u.message.reply_text.call_args
    assert "<b>tebal</b>" in sent.args[0] and sent.kwargs["parse_mode"] == "HTML"
    assert "hlm. 39" in sent.args[0]


def test_format_ditolak_telegram_jatuh_ke_teks_polos(monkeypatch):
    monkeypatch.setattr(bot, "run_agent", lambda uid, text: "Jawaban")
    u, c = make_update("tes"), make_ctx()
    u.message.reply_text = AsyncMock(side_effect=[BadRequest("can't parse entities"), None])
    asyncio.run(bot.on_text(u, c))
    assert u.message.reply_text.await_count == 2 and "parse_mode" not in u.message.reply_text.call_args.kwargs


def test_jawaban_panjang_dikirim_berbagai_pesan(monkeypatch):
    monkeypatch.setattr(bot, "run_agent", lambda uid, text: "\n\n".join("p" * 1500 for _ in range(6)))
    u = make_update("tes")
    asyncio.run(bot.on_text(u, make_ctx()))
    assert u.message.reply_text.await_count >= 3


def test_pertanyaan_terlalu_panjang_ditolak(monkeypatch):
    monkeypatch.setattr(bot, "run_agent", lambda *a: pytest.fail("tidak boleh dipanggil"))
    u = make_update("a" * 1001)
    asyncio.run(bot.on_text(u, make_ctx()))
    assert "terlalu panjang" in u.message.reply_text.call_args.args[0]


def test_grup_hanya_menjawab_saat_di_mention(monkeypatch):
    calls = []
    monkeypatch.setattr(bot, "run_agent", lambda uid, text: calls.append(text) or "ok")
    asyncio.run(bot.on_text(make_update("obrolan biasa", chat_type="supergroup"), make_ctx()))
    assert calls == []
    asyncio.run(bot.on_text(make_update("@bdl_bot berapa kunjungan?", chat_type="supergroup"), make_ctx()))
    assert calls == ["berapa kunjungan?"]  # mention dibuang dari pertanyaan


def test_allowlist_menolak_akun_lain(monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_IDS", "1, 2")
    monkeypatch.setattr(bot, "run_agent", lambda *a: pytest.fail("tidak boleh dipanggil"))
    u = make_update("halo", chat_id=3)
    asyncio.run(bot.on_text(u, make_ctx()))
    assert "belum diizinkan" in u.message.reply_text.call_args.args[0]


def test_pesan_beruntun_dari_chat_sama_tidak_diproses_ganda(monkeypatch):
    monkeypatch.setattr(bot, "run_agent", lambda *a: pytest.fail("tidak boleh dipanggil"))
    lock = asyncio.Lock()

    async def go():
        bot._locks[7] = lock
        await lock.acquire()
        u = make_update("tes", chat_id=7)
        await bot.on_text(u, make_ctx())
        return u

    u = asyncio.run(go())
    assert "masih diproses" in u.message.reply_text.call_args.args[0]


def test_reset_membuat_thread_memory_baru():
    pytest.importorskip("agent.memory", reason="agent/ (Anggota C) belum ada di branch ini")
    from agent.memory import get_thread_id
    before = get_thread_id("tg_55")
    u = make_update("/reset", chat_id=55)
    asyncio.run(bot.reset(u, make_ctx()))
    assert get_thread_id("tg_55") != before and "Percakapan baru" in u.message.reply_text.call_args.args[0]


def test_start_menampilkan_contoh_dan_perintah():
    u = make_update("/start")
    asyncio.run(bot.start(u, make_ctx()))
    text = u.message.reply_text.call_args.args[0]
    assert "Belmawa" in text and "/reset" in text


def test_token_kosong_keluar_dengan_pesan(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(SystemExit) as e:
        bot.main()
    assert "TELEGRAM_BOT_TOKEN" in str(e.value)


def test_handler_terdaftar():
    app = bot.build_app("123:ABC")
    names = {c for h in app.handlers[0] for c in getattr(h, "commands", [])}
    assert {"start", "help", "reset", "statistik", "ekspor"} <= names


# ---------- statistik & ekspor (butuh PostgreSQL) ----------
try:
    from sql.text2sql import execute_select
    execute_select("SELECT 1")
    DB_OK = True
except Exception:  # noqa: BLE001
    DB_OK = False


@pytest.mark.skipif(not DB_OK, reason="PostgreSQL / DATABASE_URL_RO belum tersedia")
def test_statistik_sesuai_dataset():
    u = make_update("/statistik")
    asyncio.run(bot.statistik(u, make_ctx()))
    text = u.message.reply_text.call_args.args[0]
    assert "<b>28</b>" in text and "<b>240</b>" in text and "Rp2.255.000" in text and "101" in text


@pytest.mark.skipif(not DB_OK, reason="PostgreSQL / DATABASE_URL_RO belum tersedia")
def test_ekspor_csv_berisi_ringkasan_bulanan():
    u = make_update("/ekspor")
    asyncio.run(bot.ekspor(u, make_ctx()))
    doc = u.message.reply_document.call_args.args[0]
    body = doc.input_file_content.decode()
    assert body.startswith("bulan,jumlah_kunjungan") and "2026-10,86,545000" in body
