"""
Manajemen Memory / Checkpointer LangGraph untuk Telkom University & Big Data Assistant.
- Default (tanpa DATABASE_URL): InMemorySaver (cepat untuk development & testing lokal)
- Persistent (dengan DATABASE_URL): PostgresSaver (state tetap tersimpan walau server restart)
"""

import os
from contextlib import contextmanager
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()

# Menyimpan versi sesi per user_id agar fitur reset chat bisa membuat thread baru yang bersih
_THREAD_VERSION: dict[str, int] = {}


def _get_database_url() -> str:
    """Ambil DATABASE_URL dari common.config jika tersedia, atau langsung dari environment."""
    try:
        from common.config import DATABASE_URL
        return str(DATABASE_URL or "").strip()
    except ImportError:
        return os.getenv("DATABASE_URL", "").strip()


def get_thread_id(user_id: str) -> str:
    """Buat thread_id LangGraph berdasarkan user_id / session ID dashboard Streamlit."""
    uid = str(user_id)
    version = _THREAD_VERSION.get(uid, 0)
    return f"session_{uid}_v{version}" if version > 0 else f"session_{uid}"


def clear_state(user_id: str) -> None:
    """Reset percakapan user dengan menaikkan versi thread_id."""
    uid = str(user_id)
    _THREAD_VERSION[uid] = _THREAD_VERSION.get(uid, 0) + 1


def get_checkpointer():
    """
    Factory untuk membuat instance checkpointer sinkron bagi build_graph().
    Otomatis memilih PostgresSaver jika DATABASE_URL diisi,
    atau fallback ke InMemorySaver jika kosong / gagal koneksi.
    """
    db_uri = _get_database_url()

    if db_uri:
        try:
            import psycopg
            from langgraph.checkpoint.postgres import PostgresSaver

            conn = psycopg.connect(db_uri, autocommit=True)
            checkpointer = PostgresSaver(conn)
            checkpointer.setup()
            print("[Memory] Menggunakan PostgresSaver (Persistent PostgreSQL).")
            return checkpointer
        except ImportError:
            print(
                "[Memory] Peringatan: 'langgraph-checkpoint-postgres' atau 'psycopg' belum terinstall.\n"
                "[Memory] Jalankan: pip install langgraph-checkpoint-postgres \"psycopg[binary]\"\n"
                "[Memory] Fallback sementara ke InMemorySaver."
            )
        except Exception as exc:
            print(f"[Memory] Gagal konek ke PostgreSQL ({exc}). Fallback ke InMemorySaver.")

    print("[Memory] Menggunakan InMemorySaver (RAM - data reset jika aplikasi dimatikan).")
    return InMemorySaver()


@contextmanager
def create_checkpointer():
    """
    Context manager bergaya hands-on untuk membuat checkpointer LangGraph.
    Otomatis memilih PostgresSaver jika DATABASE_URL diisi,
    atau fallback ke InMemorySaver jika kosong.
    """
    db_uri = _get_database_url()

    if db_uri:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver

            with PostgresSaver.from_conn_string(db_uri) as checkpointer:
                checkpointer.setup()
                print("[Memory] Menggunakan PostgresSaver (Persistent PostgreSQL).")
                yield checkpointer
                return
        except ImportError:
            print(
                "[Memory] Peringatan: 'langgraph-checkpoint-postgres' belum terinstall. "
                "Fallback sementara ke InMemorySaver."
            )
        except Exception as exc:
            print(f"[Memory] Gagal konek ke PostgreSQL ({exc}). Fallback ke InMemorySaver.")

    print("[Memory] Menggunakan InMemorySaver (RAM - data reset jika aplikasi dimatikan).")
    yield InMemorySaver()