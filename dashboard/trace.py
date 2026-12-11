"""dashboard/trace.py  (Anggota B)

Mencatat tool apa yang dipakai agent (RAG / SQL) selama satu permintaan chat,
supaya UI bisa menampilkan indikator sumber (RAG, SQL, RAG + SQL), tabel hasil
SQL, dan daftar sumber PDF (file + halaman) TANPA mengubah interface run_agent().

Cara kerja: sql_query() dan rag_search() dibungkus (wrapper) sebelum modul agent
di-import. Wrapper hanya MENCATAT hasil, tidak mengubah apa pun yang dikembalikan.
"""
from __future__ import annotations

import contextvars
import functools
import importlib
import logging
import sys
from typing import Any, Callable

log = logging.getLogger("dashboard.trace")

_current: contextvars.ContextVar[dict | None] = contextvars.ContextVar("bdl_trace", default=None)
_instrumented = False


def start() -> dict:
    """Mulai catatan baru untuk permintaan yang sedang berjalan."""
    t: dict[str, Any] = {"calls": []}
    _current.set(t)
    return t


def record(kind: str, payload: Any, result: Any) -> None:
    t = _current.get()
    if t is not None:
        t["calls"].append({"kind": kind, "input": payload, "result": result})


def _wrap(fn: Callable, kind: str) -> Callable:
    if getattr(fn, "_bdl_traced", False):
        return fn

    @functools.wraps(fn)
    def inner(*args, **kwargs):
        result = fn(*args, **kwargs)
        try:
            record(kind, args[0] if args else kwargs, result)
        except Exception:  # noqa: BLE001  pencatatan tidak boleh mengganggu agent
            log.exception("gagal mencatat trace")
        return result

    inner._bdl_traced = True  # type: ignore[attr-defined]
    return inner


def instrument() -> None:
    """Bungkus rag_search & sql_query di modul sumbernya. Panggil SEBELUM import agent."""
    global _instrumented
    if _instrumented:
        return
    _instrumented = True

    swaps: dict = {}
    targets = [
        ("sql.text2sql", "sql_query", "sql"),
        ("sql", "sql_query", "sql"),
        ("rag.retriever", "rag_search", "rag"),
        ("rag", "rag_search", "rag"),
    ]
    for module_name, attr, kind in targets:
        try:
            mod = importlib.import_module(module_name)
        except Exception as e:  # noqa: BLE001  mis. rag/ belum di-merge ke branch ini
            log.info("lewati %s (%s)", module_name, e)
            continue
        fn = getattr(mod, attr, None)
        if callable(fn) and not hasattr(fn, "invoke"):  # bukan objek @tool
            wrapped = _wrap(fn, kind)
            setattr(mod, attr, wrapped)
            swaps[fn] = wrapped

    # modul agent yang sudah terlanjur meng-import fungsi aslinya ikut diganti
    for name, mod in list(sys.modules.items()):
        if mod is None or not (name == "agent" or name.startswith("agent.")):
            continue
        for attr, val in list(vars(mod).items()):
            try:
                if val in swaps:
                    setattr(mod, attr, swaps[val])
            except TypeError:  # nilai yang tidak bisa di-hash
                continue


def summarize(t: dict | None) -> dict:
    """Ubah catatan mentah menjadi struktur yang dipakai UI."""
    kinds: list[str] = []
    sources: list[dict] = []
    seen: set[tuple] = set()
    tables: list[dict] = []
    sqls: list[str] = []
    flags = {"not_found": False, "clarification": False, "tool_error": False}

    for c in (t or {}).get("calls", []):
        res = c["result"] if isinstance(c["result"], dict) else {}
        if c["kind"] == "rag":
            if "rag" not in kinds:
                kinds.append("rag")
            for s in res.get("sources") or []:
                key = (s.get("file"), s.get("page"))
                if key not in seen:
                    seen.add(key)
                    sources.append({"file": s.get("file", ""), "page": s.get("page")})
            if res.get("found") is False:
                if res.get("error"):
                    flags["tool_error"] = True
                else:
                    flags["not_found"] = True
        elif c["kind"] == "sql":
            if "sql" not in kinds:
                kinds.append("sql")
            if res.get("needs_clarification"):
                flags["clarification"] = True
            if res.get("sql"):
                sqls.append(res["sql"])
            rows = res.get("rows") or []
            if rows and isinstance(rows[0], dict):
                tables.append({
                    "columns": list(rows[0].keys()),
                    "rows": rows[:50],
                    "total": len(rows),
                    "sql": res.get("sql", ""),
                })

    kind = "+".join(k for k in ("rag", "sql") if k in kinds) or "none"
    return {"kind": kind, "sources": sources, "tables": tables, "sql": sqls, **flags}
