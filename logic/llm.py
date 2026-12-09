"""
Client LLM Sumopod (OpenAI-compatible) untuk graph/nodes.py:
- Menggunakan SUMOPOD_API_KEY, SUMOPOD_BASE_URL, dan SUMOPOD_CHAT_MODEL dari .env
- Dilengkapi max_tokens cukup untuk reasoning model (seperti glm-5.3-flash)
- Mendukung pemanggilan teks (call_llm) dan Structured Output (call_llm_structured)
"""

import itertools
import json
import os
import re
import threading
from typing import Type, TypeVar
from dotenv import load_dotenv
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)

_PRIMARY_MODEL = os.getenv("SUMOPOD_CHAT_MODEL", "glm-5.3-flash").strip()
_EXTRA_MODELS = [
    m.strip()
    for m in os.getenv("SUMOPOD_FALLBACK_MODELS", "").split(",")
    if m.strip()
]
SUMOPOD_MODELS: list[str] = list(
    dict.fromkeys([_PRIMARY_MODEL, *_EXTRA_MODELS])
)

_MODEL_CYCLE = itertools.cycle(range(len(SUMOPOD_MODELS)))
_LOCK = threading.Lock()
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def _create_client(
    model_name: str,
    temperature: float = 0.0,
    max_tokens: int = 1024,
) -> ChatOpenAI:
    api_key = os.getenv("SUMOPOD_API_KEY", "").strip()
    base_url = os.getenv("SUMOPOD_BASE_URL", "https://ai.sumopod.com/v1").strip()

    if not api_key:
        raise ValueError("SUMOPOD_API_KEY belum diisi di file .env!")

    return ChatOpenAI(
        model=model_name,
        api_key=api_key,
        base_url=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def _is_retryable_error(exc: Exception) -> bool:
    err = str(exc).lower()
    return any(
        code in err
        for code in (
            "400",
            "invalid_argument",
            "403",
            "permission",
            "429",
            "rate_limit",
            "quota",
            "503",
            "404",
            "not_found",
        )
    )


def _clean_text(raw_content) -> str:
    if isinstance(raw_content, list):
        text = " ".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in raw_content
        )
    else:
        text = str(raw_content or "")
    return _THINK_RE.sub("", text).strip()


def call_llm(
    messages: list[BaseMessage],
    temperature: float = 0.0,
    max_tokens: int = 1024,
) -> str:
    """
    Panggil LLM Sumopod secara sinkron dengan token yang cukup untuk reasoning + jawaban.
    """
    # Pastikan minimal 1024 token agar reasoning_tokens tidak menghabiskan jatah output
    effective_tokens = max(max_tokens, 1024)

    with _LOCK:
        start_idx = next(_MODEL_CYCLE)

    last_error = None
    for offset in range(len(SUMOPOD_MODELS)):
        idx = (start_idx + offset) % len(SUMOPOD_MODELS)
        model_name = SUMOPOD_MODELS[idx]
        try:
            client = _create_client(
                model_name, temperature=temperature, max_tokens=effective_tokens
            )
            response = client.invoke(messages)
            return _clean_text(response.content)
        except Exception as exc:
            last_error = exc
            if _is_retryable_error(exc) and len(SUMOPOD_MODELS) > 1:
                print(f"[Sumopod Fallback] {model_name} gagal, pindah model berikutnya...")
                continue
            raise

    raise RuntimeError(
        f"Semua model Sumopod sedang mencapai batas kuota/error. Coba sebentar lagi. ({last_error})"
    )


def call_llm_structured(
    messages: list[BaseMessage],
    schema: Type[T],
    temperature: float = 0.0,
) -> T:
    """
    Meminta output JSON sesuai skema Pydantic secara aman untuk reasoning model (GLM).
    """
    raw = call_llm(messages, temperature=temperature, max_tokens=1024)
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()

    # Jika model mengembalikan JSON {"route": "..."}
    match = re.search(r"\{.*?\}", cleaned, flags=re.S)
    if match:
        data = json.loads(match.group(0))
        return schema.model_validate(data)

    # Fallback jika model menjawab langsung satu kata: rag / sql / both / chat
    token = cleaned.lower().strip('". \n')
    if token in ("rag", "sql", "both", "chat"):
        return schema.model_validate({"route": token})

    raise ValueError(f"Gagal mem-parsing output router: {raw!r}")