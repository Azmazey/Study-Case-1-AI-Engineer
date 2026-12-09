"""Node-node LangGraph untuk alur: rewrite -> router -> rag / sql / both / chat -> compose_answer."""

import os
from typing import Literal
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from graph.state import AgentState

# --- 1. IMPORT LLM CLIENT (Dari common/llm.py atau fallback langsung ke Gemini) ---
try:
    from common.llm import get_llm
except ImportError:
    def get_llm(temperature: float = 0.0) -> ChatGoogleGenerativeAI:
        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            google_api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"),
            temperature=temperature,
        )

# --- 2. IMPORT TOOL RAG & SQL (Dengan fallback otomatis ke graph/stubs.py) ---
USE_STUBS = os.getenv("USE_STUBS", "true").lower() == "true"

if not USE_STUBS:
    from rag.retriever import rag_search
    from sql.text2sql import sql_query
else:
    try:
        from graph.stubs import rag_search, sql_query
    except ImportError:
        def rag_search(query: str) -> dict:
            q = query.lower()
            if "gpu" in q:
                return {"found": False}
            if "ai" in q or "rps" in q:
                return {
                    "answer": (
                        "Jika RPS belum mengatur penggunaan AI, mahasiswa perlu mengonfirmasi "
                        "dan memperoleh persetujuan dosen terlebih dahulu."
                    ),
                    "sources": [{"file": "TELU-010_Panduan_Penggunaan_AI_2025.pdf", "page": 39}],
                }
            return {
                "answer": "Perlombaan tingkat nasional Belmawa mendapatkan poin TAK sesuai kategori juara.",
                "sources": [{"file": "Pedoman_TAK_2022.pdf", "page": 14}],
            }

        def sql_query(question: str) -> dict:
            q = question.lower()
            if "bima" in q:
                return {
                    "answer": "Bima Adinata (BDL-D028) melakukan 1 kunjungan selesai pada Oktober 2026 dengan total durasi 3 jam.",
                    "sql": "SELECT COUNT(*), SUM(EXTRACT(EPOCH FROM (check_out_at - check_in_at))/3600) FROM kunjungan_lab ...",
                    "rows": [{"nama": "Bima Adinata", "total_kunjungan": 1, "total_jam": 3}],
                }
            if "periode" in q:
                return {
                    "answer": "Total penerimaan kas berdasarkan periode_kas Oktober 2026 adalah Rp540.000.",
                    "sql": "SELECT SUM(nominal_bayar) FROM pembayaran_kas WHERE periode_kas = '2026-10-01' AND status_pembayaran = 'diterima'",
                    "rows": [{"total_kas": 540000}],
                }
            return {
                "answer": "Total penerimaan uang yang masuk pada Oktober 2026 berdasarkan waktu transaksi berstatus diterima adalah Rp545.000.",
                "sql": "SELECT SUM(nominal_bayar) FROM pembayaran_kas WHERE EXTRACT(MONTH FROM dibayar_pada) = 10 AND status_pembayaran = 'diterima'",
                "rows": [{"total_kas": 545000}],
            }

# --- 3. IMPORT PROMPT (Dari graph/prompts.py atau fallback default) ---
try:
    from graph.prompts import COMPOSE_SYSTEM_PROMPT, REWRITE_SYSTEM_PROMPT, ROUTER_SYSTEM_PROMPT
except ImportError:
    REWRITE_SYSTEM_PROMPT = (
        "Tugasmu menulis ulang pertanyaan terbaru user menjadi satu pertanyaan mandiri (standalone) "
        "berdasarkan riwayat percakapan sebelumnya. Jangan menjawab pertanyaannya, cukup tulis ulang "
        "agar subjek, bulan, anggota, atau metrik yang dirujuk menjadi eksplisit. "
        "Jika pertanyaan sudah mandiri dan jelas, kembalikan persis seperti aslinya."
    )

    ROUTER_SYSTEM_PROMPT = (
        "Klasifikasikan pertanyaan user untuk Telkom University & Big Data Assistant ke dalam salah satu kategori:\n"
        "- 'rag': pertanyaan seputar aturan kampus, pedoman akademik, PLPS, TAK, KP FIF, aturan penggunaan AI, atau profil & fokus study group Big Data Lab.\n"
        "- 'sql': pertanyaan seputar database lab (data anggota, status keanggotaan, riwayat kunjungan lab, durasi kunjungan, atau penerimaan pembayaran kas).\n"
        "- 'both': pertanyaan yang menggabungkan kebutuhan data database lab (SQL) DAN informasi dokumen panduan (RAG) sekaligus.\n"
        "- 'chat': sapaan ringan, ucapan terima kasih, atau obrolan umum di luar cakupan dokumen dan database."
    )

    COMPOSE_SYSTEM_PROMPT = (
        "Kamu adalah Telkom University & Big Data Assistant untuk anggota dan pengelola Big Data Lab.\n"
        "ATURAN KETAT:\n"
        "1. Jawab HANYA berdasarkan hasil RAG dan/atau SQL yang diberikan. Dilarang keras mengarang informasi.\n"
        "2. Jika menggunakan informasi dari RAG, WAJIB mencantumkan nama file sumber dan nomor halaman bukti.\n"
        "3. Jika hasil RAG menyatakan 'found: False' atau informasi tidak tersedia, sampaikan dengan jujur bahwa "
        "informasi tersebut belum tersedia pada bahan/dokumen yang diberikan tanpa mengarang prosedur.\n"
        "4. Aturan data lab: tabel pembayaran_kas hanya mencatat penerimaan (jangan menentukan tunggakan, status lunas, atau saldo); "
        "kolom check_out_at yang kosong berarti belum tercatat, bukan bukti anggota masih berada di lab.\n"
        "5. Gunakan Bahasa Indonesia yang jelas, ringkas, dan terstruktur."
    )


class RouteDecision(BaseModel):
    """Schema structured output untuk menentukan jalur node setelah router."""
    route: Literal["rag", "sql", "both", "chat"] = Field(
        description="Jalur eksekusi: 'rag', 'sql', 'both', atau 'chat'."
    )


def rewrite_node(state: AgentState) -> dict:
    """
    Node 1: Menulis ulang pertanyaan lanjutan agar memiliki konteks lengkap (standalone query).
    Jika belum ada riwayat percakapan, lewati panggilan LLM untuk menghemat kuota API.
    """
    messages = state["messages"]
    last_question = str(state["messages"][-1].content).strip()

    if len(messages) <= 1:
        return {
            "rewritten_query": last_question,
            "rag_result": None,
            "sql_result": None,
        }

    # Ambil maksimal 4 pesan sebelumnya agar hemat token
    recent_messages = messages[-5:-1]
    history_lines = []
    for msg in recent_messages:
        role = "User" if isinstance(msg, HumanMessage) else "Assistant"
        history_lines.append(f"{role}: {msg.content}")
    history_str = "\n".join(history_lines)

    llm = get_llm(temperature=0.0)
    response = llm.invoke([
        SystemMessage(content=REWRITE_SYSTEM_PROMPT),
        HumanMessage(
            content=f"Riwayat Percakapan:\n{history_str}\n\nPertanyaan Terbaru User: {last_question}"
        ),
    ])

    return {
        "rewritten_query": str(response.content).strip(),
        "rag_result": None,
        "sql_result": None,
    }


def router_node(state: AgentState) -> dict:
    """Node 2: Menentukan rute eksekusi (rag, sql, both, atau chat) menggunakan Structured Output."""
    query = state["rewritten_query"]
    llm = get_llm(temperature=0.0)
    structured_llm = llm.with_structured_output(RouteDecision)

    decision = structured_llm.invoke([
        SystemMessage(content=ROUTER_SYSTEM_PROMPT),
        HumanMessage(content=query),
    ])

    return {"route": decision.route}


def rag_node(state: AgentState) -> dict:
    """Node 3A: Memanggil rag_search() milik Anggota A."""
    result = rag_search(state["rewritten_query"])
    return {"rag_result": result}


def sql_node(state: AgentState) -> dict:
    """Node 3B: Memanggil sql_query() milik Anggota B."""
    result = sql_query(state["rewritten_query"])
    return {"sql_result": result}


def both_node(state: AgentState) -> dict:
    """Node 3C: Memanggil rag_search() dan sql_query() untuk pertanyaan gabungan."""
    query = state["rewritten_query"]
    rag_res = rag_search(query)
    sql_res = sql_query(query)
    return {
        "rag_result": rag_res,
        "sql_result": sql_res,
    }


def compose_node(state: AgentState) -> dict:
    """Node 4: Menyusun jawaban akhir dari hasil RAG, SQL, atau obrolan umum."""
    route = state["route"]
    query = state["rewritten_query"]
    rag_res = state.get("rag_result")
    sql_res = state.get("sql_result")

    # Jika SQL membutuhkan klarifikasi nama/kode anggota yang ambigu, langsung kembalikan pesannya
    if sql_res and sql_res.get("needs_clarification"):
        return {"messages": [AIMessage(content=str(sql_res["needs_clarification"]))]}

    llm = get_llm(temperature=0.2)

    if route == "chat":
        response = llm.invoke([
            SystemMessage(content=COMPOSE_SYSTEM_PROMPT),
            *state["messages"][-4:],
        ])
        return {"messages": [response]}

    context_parts = [f"Pertanyaan User: {query}"]
    if sql_res is not None:
        context_parts.append(f"Data Hasil SQL:\n{sql_res}")
    if rag_res is not None:
        context_parts.append(f"Data Hasil Dokumen (RAG):\n{rag_res}")

    response = llm.invoke([
        SystemMessage(content=COMPOSE_SYSTEM_PROMPT),
        HumanMessage(content="\n\n".join(context_parts)),
    ])

    return {"messages": [response]}