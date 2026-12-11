import { useEffect, useRef, useState } from "react";
import { Robot, UserChar, Sprite } from "./sprites.jsx";
import { AIBubble, GreetingBubble, ThinkingBubble, UserBubble } from "./Bubbles.jsx";
import { StatsModal } from "./StatsModal.jsx";
import { SettingsModal, EXAMPLES } from "./SettingsModal.jsx";
import { sfx } from "./sfx.js";

const ICON_PAL = { K: "currentColor" };
const ICONS = {
  back: ["...K....", "..KK....", ".KKKKKKK", "KKKKKKKK", ".KKKKKKK", "..KK....", "...K....", "........"],
  stats: ["........", ".......K", "..K...KK", "..K.K.KK", "K.K.K.KK", "KKKKKKKK", "KKKKKKKK", "........"],
  gear: ["...KK...", ".K.KK.K.", "..KKKK..", "KKK..KKK", "KKK..KKK", "..KKKK..", ".K.KK.K.", "...KK..."],
};

function RailButton({ icon, label, onClick }) {
  return (
    <button className="rail-btn" onClick={onClick} aria-label={label} title={label}>
      <Sprite grid={ICONS[icon]} palette={ICON_PAL} px={3} />
      <span>{label}</span>
    </button>
  );
}

function WallBackdrop() {
  const leds = [[14, 30], [14, 38], [14, 46], [14, 54], [296, 30], [296, 38], [296, 46], [296, 54]];
  return (
    <svg className="wall" viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" shapeRendering="crispEdges" aria-hidden="true">
      <rect width="320" height="180" fill="#1d2a45" />
      {Array.from({ length: 9 }, (_, i) => <rect key={i} x={i * 40} width="2" height="180" fill="#18233c" />)}
      {/* server racks */}
      {[8, 282].map((x) => (
        <g key={x}>
          <rect x={x} y="18" width="30" height="110" fill="#0f1a2b" /><rect x={x + 2} y="20" width="26" height="106" fill="#26385a" />
          {Array.from({ length: 6 }, (_, i) => <rect key={i} x={x + 4} y={24 + i * 17} width="22" height="12" fill="#14203a" />)}
        </g>
      ))}
      {leds.map(([x, y], i) => <rect key={i} className="led" x={x} y={y} width="3" height="3" fill={i % 3 ? "#3ddc84" : "#ffc857"} style={{ animationDelay: `${(i * 0.37) % 2}s` }} />)}
      {/* window */}
      <g transform="translate(112 14)">
        <rect width="96" height="62" fill="#0f1a2b" /><rect x="4" y="4" width="88" height="54" fill="#0b1230" />
        <rect x="46" y="4" width="4" height="54" fill="#0f1a2b" /><rect x="4" y="29" width="88" height="3" fill="#0f1a2b" />
        {[[12, 10], [30, 18], [60, 12], [76, 22], [20, 40], [70, 46], [38, 48]].map(([x, y], i) => <rect key={i} className="star" x={x} y={y} width="2" height="2" fill="#ffe08a" style={{ animationDelay: `${i * 0.6}s` }} />)}
        <rect x="76" y="8" width="8" height="8" fill="#e8f1ff" /><rect x="79" y="8" width="6" height="8" fill="#0b1230" />
      </g>
      {/* plakat ruang */}
      <g transform="translate(224 40)"><rect width="38" height="22" fill="#0f1a2b" /><rect x="2" y="2" width="34" height="18" fill="#243b55" /><rect x="6" y="6" width="26" height="3" fill="#3ddc84" /><rect x="6" y="12" width="16" height="3" fill="#4f9dde" /></g>
      <g transform="translate(58 40)"><rect width="38" height="22" fill="#0f1a2b" /><rect x="2" y="2" width="34" height="18" fill="#e8f6ee" /><rect x="6" y="13" width="5" height="5" fill="#3ddc84" /><rect x="14" y="9" width="5" height="9" fill="#4f9dde" /><rect x="22" y="5" width="5" height="13" fill="#ffc857" /></g>
    </svg>
  );
}

export default function ConversationRoom({ chat, settings, update, health, onBack }) {
  const { messages, pending, typingId, freshId, sessionId } = chat;
  const [text, setText] = useState("");
  const [focused, setFocused] = useState(false);
  const [talkUser, setTalkUser] = useState(false);
  const [panel, setPanel] = useState(null); // "stats" | "settings"
  const logRef = useRef(null);
  const stick = useRef(true);
  const inputRef = useRef(null);

  const aiState = pending ? "thinking" : typingId ? "talking" : "idle";
  const userState = talkUser ? "talking" : focused && text ? "typing" : "idle";
  const step = { slow: 1, normal: 2, fast: 5 }[settings.speed] ?? 2;

  const toBottom = () => {
    const el = logRef.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  };
  useEffect(toBottom, [messages, pending]);
  useEffect(() => { stick.current = true; toBottom(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const inner = logRef.current?.firstElementChild;
    if (!inner || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(toBottom); // isi bertambah (tabel, sumber, SQL) -> tetap di dasar
    ro.observe(inner);
    return () => ro.disconnect();
  }, []);

  const submit = async (value) => {
    const q = (value ?? text).trim();
    if (!q || pending) return;
    setText("");
    stick.current = true;
    if (settings.sound) sfx.send();
    setTalkUser(true);
    setTimeout(() => setTalkUser(false), 1100);
    await chat.send(q);
    inputRef.current?.focus();
  };

  const onTick = () => { toBottom(); if (settings.sound) sfx.blip(); };
  const onDone = () => { chat.doneTyping(); toBottom(); if (settings.sound) sfx.done(); };

  return (
    <main className="room">
      <WallBackdrop />
      <div className="room-shade" aria-hidden="true" />

      <nav className="rail" aria-label="Menu ruangan">
        <RailButton icon="back" label="Keluar" onClick={onBack} />
        <RailButton icon="stats" label="Statistik" onClick={() => setPanel("stats")} />
        <RailButton icon="gear" label="Atur" onClick={() => setPanel("settings")} />
      </nav>

      {health && health.agent !== "real" && (
        <div className="mode-plate" role="status">
          {health.agent === "demo" ? "MODE DEMO: jawaban contoh" : health.agent === "offline" ? "SERVER TIDAK TERJANGKAU" : "MODE STUB: agent belum tersambung"}
        </div>
      )}

      <section className="stage">
        <div className="log" ref={logRef} onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 90;
        }}>
          <div className="log-inner" aria-live="polite">
            {messages.length === 0 && <GreetingBubble animate={settings.typing} step={step} onTick={onTick} />}
            {messages.map((m) =>
              m.role === "user" ? (
                <UserBubble key={m.id} text={m.text} fresh={m.id === freshId} />
              ) : (
                <AIBubble key={m.id} msg={m} fresh={m.id === freshId} animate={settings.typing && m.id === typingId}
                          step={step} onTick={onTick} onDone={onDone} />
              )
            )}
            {pending && <ThinkingBubble />}
          </div>
        </div>

        <div className="cast">
          <div className="slot left">
            <Robot state={aiState} px={9} />
            <span className="nameplate">BDL-BOT</span>
          </div>
          <div className="mid" aria-live="off">
            <span className={`status s-${aiState}`}>
              {aiState === "thinking" ? "BDL-BOT berpikir" : aiState === "talking" ? "BDL-BOT menjawab" : "Ruang 0607"}
            </span>
          </div>
          <div className="slot right">
            <UserChar state={userState} px={9} />
            <span className="nameplate">KAMU</span>
          </div>
        </div>
      </section>

      <form className="inputbar" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        {messages.length === 0 && !pending && (
          <div className="chips" aria-label="Contoh pertanyaan">
            {EXAMPLES.map((q) => <button type="button" className="chip" key={q} onClick={() => submit(q)}>{q}</button>)}
          </div>
        )}
        <div className="input-row">
          <input
            ref={inputRef}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            maxLength={1000}
            placeholder="Tulis pertanyaanmu di sini..."
            aria-label="Pertanyaan"
            autoComplete="off"
            autoFocus={window.matchMedia?.("(pointer: fine)").matches}
          />
          <button className="px-btn send" type="submit" disabled={pending || !text.trim()}>KIRIM</button>
        </div>
      </form>

      {panel === "stats" && <StatsModal onClose={() => setPanel(null)} />}
      {panel === "settings" && (
        <SettingsModal settings={settings} update={update} health={health} sessionId={sessionId}
                       onClose={() => setPanel(null)} onReset={chat.reset} onAsk={submit} />
      )}
    </main>
  );
}
