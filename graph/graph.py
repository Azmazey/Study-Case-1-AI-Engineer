"""Inisiasi StateGraph LangGraph dengan Conditional Edges dan entry point run_agent()."""

from typing import Literal
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from graph.nodes import (
    both_node,
    compose_node,
    rag_node,
    rewrite_node,
    router_node,
    sql_node,
)
from graph.state import AgentState

# --- IMPORT CHECKPOINTER & THREAD HELPER (Dari memory/history.py) ---
try:
    from agent.memory.history import clear_state, get_checkpointer, get_thread_id
except ImportError:
    def get_checkpointer():
        return InMemorySaver()

    def get_thread_id(user_id: str) -> str:
        return str(user_id)

    def clear_state(user_id: str) -> None:
        pass


def route_from_router(
    state: AgentState,
) -> Literal["rag", "sql", "both", "chat"]:
    """Conditional Edge: arahkan dari router ke node tujuan (rag, sql, both, atau compose_answer)."""
    return state["route"]


def build_graph(checkpointer=None):
    """Rakit dan compile graph dengan checkpointer (InMemorySaver / PostgresSaver)."""
    if checkpointer is None:
        checkpointer = get_checkpointer()

    builder = StateGraph(AgentState)

    # Daftarkan seluruh node
    builder.add_node("rewrite", rewrite_node)
    builder.add_node("router", router_node)
    builder.add_node("rag", rag_node)
    builder.add_node("sql", sql_node)
    builder.add_node("both", both_node)
    builder.add_node("compose_answer", compose_node)

    # Alur utama: START -> rewrite -> router
    builder.add_edge(START, "rewrite")
    builder.add_edge("rewrite", "router")

    # Percabangan dari router ke 4 jalur
    builder.add_conditional_edges(
        "router",
        route_from_router,
        {
            "rag": "rag",
            "sql": "sql",
            "both": "both",
            "chat": "compose_answer",
        },
    )

    # Semua jalur spesialis bermuara ke compose_answer -> END
    builder.add_edge("rag", "compose_answer")
    builder.add_edge("sql", "compose_answer")
    builder.add_edge("both", "compose_answer")
    builder.add_edge("compose_answer", END)

    return builder.compile(checkpointer=checkpointer)


# Instance graph global yang siap digunakan oleh run_agent()
agent_graph = build_graph()


def run_agent(user_id: str, text: str) -> str:
    """
    Entry point utama yang dipanggil oleh dashboard Streamlit (dashboard/app.py).
    - user_id: session ID dashboard Streamlit, dipakai sebagai thread_id memory.
    - text: input pertanyaan pengguna.
    - Tidak pernah melempar exception ke pemanggil; kegagalan dikembalikan sebagai pesan teks.
    """
    if not text or not text.strip():
        return "Silakan masukkan pertanyaan terlebih dahulu."

    try:
        config = {"configurable": {"thread_id": get_thread_id(user_id)}}
        result = agent_graph.invoke(
            {"messages": [HumanMessage(content=text.strip())]},
            config=config,
        )
        return str(result["messages"][-1].content)
    except Exception as e:
        return f"Maaf, terjadi kendala saat memproses permintaan Anda: {str(e)}"


if __name__ == "__main__":
    # Cetak diagram Mermaid untuk dokumentasi (docs/architecture.md & README.md)
    print(agent_graph.get_graph().draw_mermaid())