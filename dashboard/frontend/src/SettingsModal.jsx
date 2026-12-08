import { Modal } from "./Modal.jsx";

export const EXAMPLES = [
  "Berapa penerimaan uang yang masuk pada Oktober 2026?",
  "Kalau berdasarkan periode kas Oktober?",
  "Berapa TAK yang didapat dari perlombaan Belmawa?",
  "Apa SOP peminjaman GPU Big Data Lab?",
];

function Switch({ label, checked, onChange, hint }) {
  return (
    <div className="setting">
      <div><b>{label}</b>{hint && <small>{hint}</small>}</div>
      <button role="switch" aria-checked={checked} className={`switch ${checked ? "on" : ""}`} onClick={() => onChange(!checked)}>
        <span>{checked ? "ON" : "OFF"}</span>
      </button>
    </div>
  );
}

export function SettingsModal({ settings, update, onClose, health, sessionId, onReset, onAsk }) {
  return (
    <Modal title="PENGATURAN" onClose={onClose}>
      <Switch label="Efek mengetik" hint="Jawaban muncul huruf demi huruf. Klik balon untuk melewati." checked={settings.typing} onChange={(v) => update({ typing: v })} />
      <div className="setting">
        <div><b>Kecepatan mengetik</b></div>
        <div className="seg" role="radiogroup" aria-label="Kecepatan mengetik">
          {[["slow", "Pelan"], ["normal", "Normal"], ["fast", "Cepat"]].map(([v, t]) => (
            <button key={v} role="radio" aria-checked={settings.speed === v} className={settings.speed === v ? "on" : ""} onClick={() => update({ speed: v })}>{t}</button>
          ))}
        </div>
      </div>
      <Switch label="Suara 8-bit" hint="Bunyi ketik, pintu, dan kirim." checked={settings.sound} onChange={(v) => update({ sound: v })} />
      <Switch label="Kurangi animasi" hint="Matikan gerakan latar dan transisi pintu." checked={settings.reduceMotion} onChange={(v) => update({ reduceMotion: v })} />

      <h3>Contoh pertanyaan</h3>
      <div className="examples">
        {EXAMPLES.map((q) => <button key={q} className="chip" onClick={() => { onAsk(q); onClose(); }}>{q}</button>)}
      </div>

      <h3>Sesi</h3>
      <p className="muted small-note">
        ID sesi <code>{sessionId.slice(0, 8)}</code> dipakai sebagai thread memory agent.
        {health && <> Agent: <b>{health.agent}</b>. Database: <b>{health.database ? "terhubung" : "tidak terhubung"}</b>.</>}
      </p>
      <div className="modal-actions">
        <button className="px-btn danger" onClick={() => { onReset(); onClose(); }}>PERCAKAPAN BARU</button>
      </div>
    </Modal>
  );
}
