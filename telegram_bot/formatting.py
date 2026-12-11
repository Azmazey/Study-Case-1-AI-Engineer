"""Ubah jawaban agent (markdown ringan) menjadi HTML yang didukung Telegram, dan pecah pesan panjang."""
from __future__ import annotations

import html
import re

MAX_LEN = 3500  # batas Telegram 4096, disisakan untuk tag HTML

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`([^`\n]+)`")
_BULLET = re.compile(r"^(\s*)[*•-]\s+", re.M)
_ROW = re.compile(r"^\s*\|.*\|\s*$")
_SEP = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")


def _inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = _BOLD.sub(r"<b>\1</b>", text)
    text = _CODE.sub(r"<code>\1</code>", text)
    return _BULLET.sub(lambda m: f"{m.group(1)}• ", text)


def _table_to_pre(rows: list[str]) -> str:
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not _SEP.match(r) or "-" not in r]
    cells = [r for r in cells if any(r)]
    if not cells:
        return ""
    width = max(len(r) for r in cells)
    cells = [r + [""] * (width - len(r)) for r in cells]
    sizes = [max(len(r[i]) for r in cells) for i in range(width)]
    lines = ["  ".join(c.ljust(sizes[i]) for i, c in enumerate(r)).rstrip() for r in cells]
    return "<pre>" + html.escape("\n".join(lines), quote=False) + "</pre>"


def to_html(text: str) -> str:
    out: list[str] = []
    lines = text.replace("\r", "").split("\n")
    i = 0
    while i < len(lines):
        if _ROW.match(lines[i]):
            block = []
            while i < len(lines) and _ROW.match(lines[i]):
                block.append(lines[i])
                i += 1
            out.append(_table_to_pre(block))
        else:
            out.append(_inline(lines[i]))
            i += 1
    return "\n".join(out).strip()


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """Pecah di batas paragraf/baris. Tabel markdown dijaga utuh selama masih muat."""
    paragraphs = re.split(r"\n{2,}", text.strip())
    chunks: list[str] = []
    cur = ""
    for para in paragraphs:
        pieces = [para]
        if len(para) > limit:  # paragraf sangat panjang: pecah per baris, lalu per potongan kasar
            pieces = []
            buf = ""
            for line in para.split("\n"):
                while len(line) > limit:
                    if buf:
                        pieces.append(buf)
                        buf = ""
                    pieces.append(line[:limit])
                    line = line[limit:]
                if len(buf) + len(line) + 1 > limit and buf:
                    pieces.append(buf)
                    buf = ""
                buf = f"{buf}\n{line}" if buf else line
            if buf:
                pieces.append(buf)
        for piece in pieces:
            if cur and len(cur) + len(piece) + 2 > limit:
                chunks.append(cur)
                cur = piece
            else:
                cur = f"{cur}\n\n{piece}" if cur else piece
    if cur:
        chunks.append(cur)
    return chunks or [""]
