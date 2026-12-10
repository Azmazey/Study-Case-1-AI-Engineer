import { Fragment } from "react";

// Renderer markdown ringan: paragraf, daftar, tabel GFM, **tebal**, *miring*, `kode`.
function inline(text, keyBase) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g);
  return parts.map((p, i) => {
    if (/^\*\*[^*]+\*\*$/.test(p)) return <strong key={keyBase + i}>{p.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(p)) return <code key={keyBase + i}>{p.slice(1, -1)}</code>;
    if (/^\*[^*\s][^*]*\*$/.test(p)) return <em key={keyBase + i}>{p.slice(1, -1)}</em>;
    return <Fragment key={keyBase + i}>{p}</Fragment>;
  });
}

const isTableRow = (l) => /^\s*\|.*\|\s*$/.test(l);
const isSep = (l) => /^\s*\|?[\s:|-]+\|?\s*$/.test(l) && l.includes("-");
const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export function Markdown({ text }) {
  const lines = text.replace(/\r/g, "").split("\n");
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (isTableRow(line) && i + 1 < lines.length && isSep(lines[i + 1])) {
      const head = cells(line);
      const rows = [];
      i += 2;
      while (i < lines.length && isTableRow(lines[i])) rows.push(cells(lines[i++]));
      blocks.push({ t: "table", head, rows });
    } else if (/^\s*[-*•]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*•]\s+/, ""));
      blocks.push({ t: "ul", items });
    } else if (/^\s*\d+[.)]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+[.)]\s+/, ""));
      blocks.push({ t: "ol", items });
    } else {
      const buf = [];
      while (i < lines.length && lines[i].trim() && !isTableRow(lines[i]) && !/^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) buf.push(lines[i++]);
      blocks.push({ t: "p", text: buf.join(" ") });
    }
  }
  return (
    <div className="md">
      {blocks.map((b, k) => {
        if (b.t === "p") return <p key={k}>{inline(b.text, `p${k}`)}</p>;
        if (b.t === "ul") return <ul key={k}>{b.items.map((it, j) => <li key={j}>{inline(it, `u${k}${j}`)}</li>)}</ul>;
        if (b.t === "ol") return <ol key={k}>{b.items.map((it, j) => <li key={j}>{inline(it, `o${k}${j}`)}</li>)}</ol>;
        return (
          <div className="table-wrap" key={k}>
            <table className="px-table">
              <thead><tr>{b.head.map((h, j) => <th key={j}>{inline(h, `h${k}${j}`)}</th>)}</tr></thead>
              <tbody>{b.rows.map((r, j) => <tr key={j}>{r.map((c, n) => <td key={n}>{inline(c, `c${k}${j}${n}`)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}
