import { useCallback, useEffect, useRef, useState } from "react";
import { sendChat } from "./api.js";

const KEY = "bdl.chat.v1";
const newId = () =>
  (globalThis.crypto?.randomUUID?.() ?? `s${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`);

function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "null");
    if (raw?.sessionId && Array.isArray(raw.messages)) return raw;
  } catch { /* abaikan */ }
  return { sessionId: newId(), messages: [] };
}

/** Riwayat percakapan + session id (dipakai backend sebagai thread_id memory agent). */
export function useChat() {
  const [{ sessionId, messages }, setState] = useState(load);
  const [pending, setPending] = useState(false);
  const [typingId, setTypingId] = useState(null); // balasan AI yang sedang "diketik"
  const [freshId, setFreshId] = useState(null);
  const busy = useRef(false);

  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify({ sessionId, messages: messages.slice(-60) })); } catch { /* penuh */ }
  }, [sessionId, messages]);

  const push = (m) => setState((s) => ({ ...s, messages: [...s.messages, m] }));

  const send = useCallback(async (text) => {
    const msg = text.trim();
    if (!msg || busy.current) return false;
    busy.current = true;
    const uid = `u${Date.now()}`;
    push({ id: uid, role: "user", text: msg });
    setFreshId(uid);
    setPending(true);
    try {
      const r = await sendChat(sessionId, msg);
      const id = `a${Date.now()}`;
      push({
        id, role: "ai", text: r.answer || "(jawaban kosong)", kind: r.kind, sources: r.sources || [],
        tables: r.tables || [], sql: r.sql || [], notFound: r.not_found, clarification: r.clarification, elapsed: r.elapsed,
      });
      setFreshId(id);
      setTypingId(id);
    } catch (e) {
      const id = `a${Date.now()}`;
      push({ id, role: "ai", kind: "error", text: `Tidak bisa menghubungi server: ${e.message}. Pastikan backend FastAPI berjalan.`, sources: [], tables: [], sql: [] });
      setFreshId(id);
    } finally {
      setPending(false);
      busy.current = false;
    }
    return true;
  }, [sessionId]);

  const reset = useCallback(() => {
    setState({ sessionId: newId(), messages: [] });
    setTypingId(null);
    setFreshId(null);
  }, []);

  return { sessionId, messages, pending, typingId, freshId, send, reset, doneTyping: () => setTypingId(null) };
}
