"""
Manajemen Memory / Checkpointer LangGraph untuk Telkom University & Big Data Assistant.
- Default (tanpa DATABASE_URL / Postgres belum aktif): InMemorySaver
- Persistent (dengan DATABASE_URL atau konfigurasi POSTGRES_*): PostgresSaver
"""

import os
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()

_THREAD_VERSION: dict[str, int] = {}
_DB_CONN = None


def _get_write_database_url() -> str:
    """
    Ambil URL PostgreSQL dengan hak tulis (bukan DATABASE_URL_RO) karena
    PostgresSaver.setup() perlu membuat tabel checkpoint.
    """
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return explicit

    user = os.getenv("POSTGRES_USER", "").strip()
    password = os.getenv("POSTGRES_PASSWORD", "").strip()
    db_name = os.getenv("POSTGRES_DB", "").strip()
    host = os.getenv("POSTGRES_HOST", "localhost").strip()
    port = os.getenv("DB_PORT", "5432").strip()

    if user and password and db_name:
        return f"postgresql://{user}:{password}@{host}:{port}/{db_name}"
    return ""


def get_thread_id(user_id: str) -> str:
    uid = str(user_id)
    version = _THREAD_VERSION.get(uid, 0)
    return f"session_{uid}_v{version}" if version > 0 else f"session_{uid}"


def clear_state(user_id: str) -> None:
    uid = str(user_id)
    _THREAD_VERSION[uid] = _THREAD_VERSION.get(uid, 0) + 1


def get_checkpointer():
    global _DB_CONN
    db_uri = _get_write_database_url()
    if db_uri:
        try:
            import psycopg
            from langgraph.checkpoint.postgres import PostgresSaver

            _DB_CONN = psycopg.connect(db_uri, autocommit=True)
            checkpointer = PostgresSaver(_DB_CONN)
            checkpointer.setup()
            print("[Memory] Menggunakan PostgresSaver (Persistent PostgreSQL).")
            return checkpointer
        except Exception as exc:
            print(f"[Memory] Gagal konek ke PostgreSQL ({exc}). Fallback ke InMemorySaver.")

    print("[Memory] Menggunakan InMemorySaver (RAM).")
    return InMemorySaver()