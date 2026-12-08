import { useEffect, useRef, useState } from "react";
import { Markdown } from "./Markdown.jsx";
import { cell, humanize } from "./format.js";

const TAIL = ["XooooX", "XooX..", "XoX...", "XX...."];

function Tail() {
  return (
    <svg className="tail" viewBox="0 0 6 4" width="24" height="16" shapeRendering="crispEdges" aria-hidden="true">
      {TAIL.flatMap((row, y) =>
        [...row].map((c, x) => (c === "." ? null : <rect key={`${x}${y}`} x={x} y={y} width="1" height="1" className={c === "X" ? "x" : "o"} />))
      )}
    </svg>
  );
}

const KIND = {
  rag: { cls: "rag", label: "RAG", sub: "dokumen PDF" },
  sql: { cls: "sql", label: "SQL", sub: "database lab" },
  "rag+sql": { cls: "both", label: "RAG + SQL", sub: "PDF dan database" },
  none: { cls: "chat", label: "CHAT", sub: "tanpa tool" },
  error: { cls: "err", label: "ERROR", sub: "gagal" },
};

export function SourceBadge({ kind = "none" }) {
  const k = KIND[kind] || KIND.none;
  return <span className={`src src-${k.cls}`} title={`Sumber jawaban: ${k.sub}`}><i aria-hidden="true" />{k.label}</span>;
}

export function UserBubble({ text, fresh }) {
  return (
    <div className="bubble-row user">
      <div className={`bubble user ${fresh ? "pop" : ""}`}>
        <p className="plain">{text}</p>
        <Tail />
      </div>
    </div>
  );
}

export function ThinkingBubble() {
  return (
    <div className="bubble-row ai">
      <div className="bubble ai thinking pop" role="status" aria-label="BDL-BOT sedang berpikir">
        <span className="dots" aria-hidden="true"><i /><i /><i /></span>
        <Tail />
      </div>
    </div>
  );
}

function useTypewriter(text, enabled, step, onTick, onDone) {
  const [n, setN] = useState(enabled ? 0 : text.length);
  const skip = useRef(false);
  const cb = useRef({ onTick, onDone });
  cb.current = { onTick, onDone };

  useEffect(() => {
    skip.current = false;
    if (!enabled) { setN(text.length); return undefined; }
    setN(0);
    let i = 0, tick = 0;
    const per = Math.max(step, Math.ceil(text.length / 160));
    const id = setInterval(() => {
      i = skip.current ? text.length : i + per;
      if (i >= text.length) {
        clearInterval(id);
        setN(text.length);
        cb.current.onDone?.();
      } else {
        setN(i);
        if (++tick % 3 === 0) cb.current.onTick?.();
      }
    }, 22);
    return () => clearInterval(id);
  }, [text, enabled, step]);

  return [n, () => { skip.current = true; }];
}

function DataTable({ table }) {
  const [all, setAll] = useState(false);
  const rows = all ? table.rows : table.rows.slice(0, 8);
  return (
    <div className="data">
      <div className="table-wrap">
        <table className="px-table">
          <thead><tr>{table.columns.map((c) => <th key={c}>{humanize(c)}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{table.columns.map((c) => <td key={c} className={typeof r[c] === "number" ? "num" : ""}>{cell(c, r[c])}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {table.rows.length > 8 && !all && <button className="link-btn" onClick={() => setAll(true)}>Tampilkan semua ({table.total} baris)</button>}
      {table.total > table.rows.length && <small className="muted">Menampilkan {table.rows.length} dari {table.total} baris.</small>}
    </div>
  );
}

export function AIBubble({ msg, animate, fresh, step, onTick, onDone }) {
  const [n, skip] = useTypewriter(msg.text, animate, step, onTick, onDone);
  const typing = n < msg.text.length;
  const shown = typing ? msg.text.slice(0, n) : msg.text;
  return (
    <div className="bubble-row ai">
      <div className={`bubble ai ${fresh ? "pop" : ""} ${msg.kind === "error" ? "is-error" : ""}`} onClick={typing ? skip : undefined} title={typing ? "Klik untuk melewati" : undefined}>
        <div className="tag-row">
          <SourceBadge kind={msg.kind} />
          {msg.notFound && <span className="chip warn">tidak ditemukan di dokumen</span>}
          {msg.clarification && <span className="chip warn">butuh klarifikasi</span>}
        </div>
        <Markdown text={shown} />
        {typing && <span className="caret" aria-hidden="true" />}
        {!typing && (
          <>
            {msg.tables?.map((t, i) => <DataTable key={i} table={t} />)}
            {msg.sources?.length > 0 && (
              <div className="sources">
                <span className="src-title">Bukti PDF</span>
                {msg.sources.map((s) => (
                  <span className="chip pdf" key={`${s.file}${s.page}`} title={s.file}>{s.doc_id} · hlm. {s.page}</span>
                ))}
              </div>
            )}
            {msg.sql?.length > 0 && (
              <details className="sqlbox">
                <summary>Lihat SQL</summary>
                {msg.sql.map((q, i) => <pre key={i}>{q}</pre>)}
              </details>
            )}
          </>
        )}
        <Tail />
      </div>
    </div>
  );
}

export function GreetingBubble({ animate, step, onTick }) {
  const text = "Halo! Aku BDL-BOT, asisten Big Data Lab Telkom University. Tanyakan panduan kampus (dari PDF) atau data kunjungan dan kas lab (dari database).";
  const [n, skip] = useTypewriter(text, animate, step, onTick);
  const typing = n < text.length;
  return (
    <div className="bubble-row ai">
      <div className="bubble ai pop" onClick={typing ? skip : undefined}>
        <p className="plain">{text.slice(0, n)}</p>
        {typing && <span className="caret" aria-hidden="true" />}
        <Tail />
      </div>
    </div>
  );
}
