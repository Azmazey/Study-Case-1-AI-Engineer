"""Definisi State LangGraph untuk Telkom University & Big Data Assistant."""

from typing import Annotated, Any, Literal, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """State percakapan bersama yang dibaca, diperbarui node, dan disimpan Checkpointer."""

    # Riwayat pesan percakapan (menggunakan reducer add_messages agar append, bukan timpa)
    messages: Annotated[list[BaseMessage], add_messages]

    # Pertanyaan terbaru yang sudah ditulis ulang agar mandiri (mengatasi pertanyaan lanjutan)
    rewritten_query: str

    # Jalur eksekusi yang diputuskan oleh router_node (selaras dengan nodes.py & graph.py)
    route: Literal["rag", "sql", "both", "chat"]

    # Hasil kembalian dari rag_search(query) milik Anggota A
    rag_result: dict[str, Any] | None

    # Hasil kembalian dari sql_query(question) milik Anggota B
    sql_result: dict[str, Any] | None