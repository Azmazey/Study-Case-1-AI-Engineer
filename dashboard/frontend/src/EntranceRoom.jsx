import { useEffect, useRef, useState } from "react";
import { Logo } from "./Logo.jsx";
import { Sprite, robotGrid } from "./sprites.jsx";
import { sfx } from "./sfx.js";

const LAMPS = [-72, 24, 216, 312];
const PEEK_PAL = { K: "#1b1030", W: "#dbe7f5", B: "#4f9dde", D: "#35508a", G: "#3ddc84", Y: "#ffc857", R: "#e5484d" };

function Hallway() {
  return (
    <svg className="bg" viewBox="0 0 240 200" shapeRendering="crispEdges" aria-hidden="true">
      <defs>
        <pattern id="floor" width="32" height="16" patternUnits="userSpaceOnUse" x="0" y="136">
          <rect width="32" height="16" fill="#2f3350" />
          <rect width="16" height="8" fill="#3a3f5c" />
          <rect x="16" y="8" width="16" height="8" fill="#3a3f5c" />
        </pattern>
        <pattern id="panels" width="48" height="122" patternUnits="userSpaceOnUse" x="0" y="14">
          <rect width="48" height="122" fill="#243b55" />
          <rect width="2" height="122" fill="#1c2f46" />
          <rect x="2" width="1" height="122" fill="#31506f" />
        </pattern>
      </defs>
      <rect x="-800" y="-800" width="1840" height="814" fill="#0d1020" />
      <rect x="-800" y="14" width="1840" height="122" fill="url(#panels)" />
      <rect x="-800" y="14" width="1840" height="2" fill="#0d1020" />
      <rect x="-800" y="98" width="1840" height="32" fill="#1c2f46" />
      <rect x="-800" y="98" width="1840" height="1" fill="#3b5d82" />
      <rect x="-800" y="130" width="1840" height="6" fill="#0f1a2b" />
      <rect x="-800" y="130" width="1840" height="1" fill="#31506f" />
      <rect x="-800" y="136" width="1840" height="800" fill="url(#floor)" />

      {LAMPS.map((x) => (
        <g key={x} className="lamp">
          <polygon className="glow" points={`${x - 7},24 ${x + 7},24 ${x + 40},136 ${x - 40},136`} fill="#ffc857" />
          <rect x={x} y="14" width="1" height="7" fill="#0f1a2b" />
          <rect x={x - 8} y="21" width="17" height="3" fill="#1b1030" />
          <rect x={x - 6} y="22" width="13" height="2" fill="#ffe08a" />
        </g>
      ))}

      {/* rug */}
      <rect x="74" y="142" width="92" height="22" fill="#5b1f2e" />
      <rect x="76" y="144" width="88" height="18" fill="#7a2c3d" />
      <rect x="80" y="148" width="80" height="10" fill="#5b1f2e" />

      {/* plant */}
      <g transform="translate(22 100)">
        <rect x="6" y="20" width="14" height="12" fill="#8a4b2a" /><rect x="4" y="18" width="18" height="3" fill="#a8613a" />
        <g className="sway">
          <rect x="12" y="6" width="2" height="12" fill="#1f7a45" />
          <rect x="4" y="4" width="8" height="4" fill="#2fb36a" /><rect x="14" y="2" width="9" height="4" fill="#3ddc84" />
          <rect x="2" y="10" width="9" height="3" fill="#3ddc84" /><rect x="14" y="9" width="9" height="3" fill="#2fb36a" />
          <rect x="9" y="0" width="6" height="4" fill="#2fb36a" />
        </g>
      </g>

      {/* poster */}
      <g transform="translate(54 52)">
        <rect width="30" height="38" fill="#0f1a2b" /><rect x="2" y="2" width="26" height="34" fill="#e8f6ee" />
        <rect x="6" y="22" width="4" height="10" fill="#3ddc84" /><rect x="12" y="16" width="4" height="16" fill="#4f9dde" />
        <rect x="18" y="10" width="4" height="22" fill="#ffc857" /><rect x="6" y="6" width="18" height="2" fill="#1b1030" />
      </g>

      {/* bulletin board */}
      <g transform="translate(190 50)">
        <rect width="44" height="38" fill="#4a2c17" /><rect x="2" y="2" width="40" height="34" fill="#b07a4a" />
        <rect x="5" y="5" width="14" height="12" fill="#fffdf5" /><rect x="22" y="6" width="16" height="10" fill="#ffe08a" />
        <rect x="7" y="21" width="12" height="11" fill="#ffb3c1" /><rect x="23" y="20" width="14" height="13" fill="#d9f7e4" />
        <rect x="11" y="4" width="2" height="2" fill="#e5484d" /><rect x="29" y="5" width="2" height="2" fill="#e5484d" />
      </g>

      {/* dust motes */}
      {[[30, 60, 0], [100, 110, 1.4], [150, 40, 2.6], [210, 100, 0.8], [70, 20, 3.4]].map(([x, y, d], i) => (
        <rect key={i} className="mote" x={x} y={y} width="1" height="1" fill="#ffe08a" style={{ animationDelay: `${d}s` }} />
      ))}
    </svg>
  );
}

export default function EntranceRoom({ onEnter, sound, reduceMotion }) {
  const [phase, setPhase] = useState("idle"); // idle | opening | zoom
  const timers = useRef([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  const enter = () => {
    if (phase !== "idle") return;
    if (sound) sfx.door();
    if (reduceMotion) { onEnter(); return; }
    setPhase("opening");
    timers.current.push(setTimeout(() => setPhase("zoom"), 950));
    timers.current.push(setTimeout(onEnter, 1850));
  };

  return (
    <main className={`entrance phase-${phase}`}>
      <div className="scene">
        <Hallway />

        <div className="sign" aria-hidden="true">BIG DATA LAB</div>
        <div className="plaque" aria-label="Ruang 0620"><span>0620</span></div>

        <button className="door" onClick={enter} disabled={phase !== "idle"} aria-label="Buka pintu Big Data Lab, ruang 0620">
          <span className="doorway" aria-hidden="true">
            <Sprite grid={robotGrid({ eyes: "open", mouth: "closed" })} palette={PEEK_PAL} px={4} className="peek" />
          </span>
          <span className="leaf" aria-hidden="true">
            <span className="panel p1" /><span className="panel p2" />
            <span className="badge"><Logo /></span>
            <span className="kick" />
            <span className="handle" />
          </span>
        </button>

        <p className="hint">{phase === "idle" ? "Klik pintu untuk masuk" : "Membuka pintu..."}</p>
      </div>
      <div className="flash" aria-hidden="true" />
    </main>
  );
}
