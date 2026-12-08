// Semua pemanggilan ke backend FastAPI ada di sini.
async function request(path, options) {
  const res = await fetch(path, options);
  let data = null;
  try { data = await res.json(); } catch { /* bukan JSON */ }
  if (!res.ok) {
    const detail = data?.error || (typeof data?.detail === "string" ? data.detail : "");
    throw new Error(detail || `Server membalas ${res.status}`);
  }
  return data;
}

export const sendChat = (sessionId, message) =>
  request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message }),
  });

export const getSummary = () => request("/api/summary");
export const getHealth = () => request("/api/health");
export const CSV_URL = "/api/export/ringkasan.csv";
