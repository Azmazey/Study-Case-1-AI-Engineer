"""Node-node LangGraph untuk alur: rewrite -> router -> rag / sql / both / chat -> compose_answer."""

import os
import re
from typing import Literal
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agent.state import AgentState
from agent.llm import call_llm, call_llm_structured
from agent.prompts import (
    COMPOSE_SYSTEM_PROMPT,
    REWRITE_SYSTEM_PROMPT,
    ROUTER_SYSTEM_PROMPT,
    SPLIT_SYSTEM_PROMPT,
)

load_dotenv()

# Set USE_STUBS=true di .env saat testing mandiri; set false saat digabung dengan repo A & B
USE_STUBS = os.getenv("USE_STUBS", "false").lower() == "true"


def _call_rag(query: str) -> dict:
    """Panggil rag_search (Anggota A). Stub hanya dipakai bila USE_STUBS=true (tes mandiri)."""
    if USE_STUBS:
        from agent.stubs import rag_search
        return rag_search(query)
    try:
        import rag.retriever as rag_mod  # diakses saat dipanggil agar wrapper pelacak dashboard ikut terpakai
        return rag_mod.rag_search(query)
    except Exception as e:  # noqa: BLE001  jangan diam-diam memakai data palsu
        return {"found": False, "error": f"Modul RAG tidak dapat dipakai: {str(e)[:150]}"}


def _call_sql(question: str) -> dict:
    """Panggil sql_query (Anggota B). Stub hanya dipakai bila USE_STUBS=true (tes mandiri)."""
    if USE_STUBS:
        from agent.stubs import sql_query
        return sql_query(question)
    try:
        import sql.text2sql as sql_mod
        return sql_mod.sql_query(question)
    except Exception as e:  # noqa: BLE001
        return {"answer": f"Maaf, modul SQL tidak dapat dipakai: {str(e)[:150]}", "sql": "", "rows": []}


class RouteDecision(BaseModel):
    route: Literal["rag", "sql", "both", "chat"] = Field(
        description="Jalur eksekusi: 'rag', 'sql', 'both', atau 'chat'."
    )


class SplitQuery(BaseModel):
    sql_question: str
    rag_question: str


# Permintaan mengirim/mengunduh berkas PDF asli = fitur opsional (Google Drive) yang tidak ada di prototipe ini.
_FILE_REQUEST = re.compile(r"\b(kirim|kirimkan|unduh|download|lampirkan)\b.*\b(pdf|file|berkas)\b|\bpdf asli\b", re.I)
_FILE_REPLY = (
    "Maaf, fitur mengirim file PDF asli belum tersedia di prototipe ini. Aku bisa menjelaskan isi dokumen tersebut "
    "lengkap dengan nama file dan nomor halamannya. Bagian mana yang ingin kamu ketahui?"
)


# Pertanyaan lanjutan biasanya pendek atau memakai kata rujukan. Pertanyaan yang sudah lengkap TIDAK ditulis ulang
# (menghemat budget dan mencegah LLM menyisipkan filter dari riwayat, mis. nama anggota yang tidak ditanyakan).
_FOLLOWUP = re.compile(
    r"\b(kalau|kalo|bagaimana dengan|gimana|lalu|terus|tadi|itu|tersebut|dia|beliau|mereka|sebelumnya|"
    r"yang sama|juga|lainnya|dan untuk|untuk .{1,25} saja)\b|\b\w{3,}nya\b",
    re.I,
)


def _needs_rewrite(question: str) -> bool:
    return len(question.split()) <= 6 or bool(_FOLLOWUP.search(question))


def _split_query(query: str) -> tuple[str, str]:
    """Pecah pertanyaan gabungan agar RAG hanya menerima bagian dokumen dan SQL hanya bagian data lab.
    Gagal memecah -> pakai pertanyaan utuh untuk keduanya (perilaku lama)."""
    try:
        d = call_llm_structured(
            [SystemMessage(content=SPLIT_SYSTEM_PROMPT), HumanMessage(content=query)],
            schema=SplitQuery,
            temperature=0.0,
        )
        if d.sql_question.strip() and d.rag_question.strip():
            return d.sql_question.strip(), d.rag_question.strip()
    except Exception:  # noqa: BLE001
        pass
    return query, query


def rewrite_node(state: AgentState) -> dict:
    messages = state["messages"]
    last_question = str(messages[-1].content).strip()

    if len(messages) <= 1:
        return {"rewritten_query": last_question, "rag_result": None, "sql_result": None}

    if not _needs_rewrite(last_question):
        return {"rewritten_query": last_question, "rag_result": None, "sql_result": None}

    recent_messages = messages[-5:-1]
    history_str = "\n".join(
        f"{'User' if isinstance(m, HumanMessage) else 'Assistant'}: {m.content}"
        for m in recent_messages
    )

    rewritten = call_llm(
        [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(
                content=f"Riwayat Percakapan:\n{history_str}\n\nPertanyaan Terbaru User: {last_question}"
            ),
        ],
        temperature=0.0,
        max_tokens=150,
    )

    return {
        "rewritten_query": rewritten,
        "rag_result": None,
        "sql_result": None,
    }


def router_node(state: AgentState) -> dict:
    query = state["rewritten_query"]
    if _FILE_REQUEST.search(query):
        return {"route": "chat"}
    decision = call_llm_structured(
        [
            SystemMessage(content=ROUTER_SYSTEM_PROMPT),
            HumanMessage(content=query),
        ],
        schema=RouteDecision,
        temperature=0.0,
    )
    return {"route": decision.route}


def rag_node(state: AgentState) -> dict:
    return {"rag_result": _call_rag(state["rewritten_query"])}


def sql_node(state: AgentState) -> dict:
    return {"sql_result": _call_sql(state["rewritten_query"])}


def both_node(state: AgentState) -> dict:
    sql_q, rag_q = _split_query(state["rewritten_query"])
    return {
        "rag_result": _call_rag(rag_q),
        "sql_result": _call_sql(sql_q),
    }


def compose_node(state: AgentState) -> dict:
    route = state["route"]
    query = state["rewritten_query"]
    rag_res = state.get("rag_result")
    sql_res = state.get("sql_result")

    # 1. Jalur SQL tunggal: langsung teruskan klarifikasi atau jawaban matang dari text2sql.py
    if route == "sql" and sql_res:
        if sql_res.get("needs_clarification"):
            return {"messages": [AIMessage(content=str(sql_res["needs_clarification"]))]}
        if sql_res.get("answer"):
            return {"messages": [AIMessage(content=str(sql_res["answer"]))]}

    # 2. Jalur RAG tunggal: langsung teruskan jawaban bersitasi atau status not found dari retriever.py
    if route == "rag" and rag_res:
        if rag_res.get("answer"):
            return {"messages": [AIMessage(content=str(rag_res["answer"]))]}
        if rag_res.get("error"):
            return {"messages": [AIMessage(content=f"Maaf, pencarian dokumen terkendala: {rag_res['error']}")]}
        return {"messages": [AIMessage(content="Informasi tersebut belum tersedia pada dokumen yang diberikan.")]}

    # 3. Jalur gabungan ('both'): cek apakah SQL butuh klarifikasi lebih dulu
    if route == "both" and sql_res and sql_res.get("needs_clarification"):
        return {"messages": [AIMessage(content=str(sql_res["needs_clarification"]))]}

    if route == "chat":
        if _FILE_REQUEST.search(query):
            return {"messages": [AIMessage(content=_FILE_REPLY)]}
        reply = call_llm(
            [SystemMessage(content=COMPOSE_SYSTEM_PROMPT), *state["messages"][-4:]],
            temperature=0.2,
            max_tokens=300,
        )
        return {"messages": [AIMessage(content=reply)]}

    context_parts = [f"Pertanyaan User: {query}"]
    if sql_res is not None:
        context_parts.append(f"Data Hasil SQL:\n{sql_res}")
    if rag_res is not None:
        context_parts.append(f"Data Hasil Dokumen (RAG):\n{rag_res}")

    reply = call_llm(
        [
            SystemMessage(content=COMPOSE_SYSTEM_PROMPT),
            HumanMessage(content="\n\n".join(context_parts)),
        ],
        temperature=0.2,
        max_tokens=512,
    )
    return {"messages": [AIMessage(content=reply)]}