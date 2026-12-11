import { useEffect, useMemo, useState } from "react";

/** Gambar grid ASCII menjadi SVG pixel art (tiap huruf = 1 piksel, '.' = transparan). */
export function Sprite({ grid, palette, px = 10, className = "", title }) {
  const rects = useMemo(() => {
    const out = [];
    grid.forEach((row, y) => {
      let x = 0;
      while (x < row.length) {
        const ch = row[x];
        if (ch === "." || !palette[ch]) { x++; continue; }
        let end = x + 1;
        while (end < row.length && row[end] === ch) end++;
        out.push(<rect key={`${y}-${x}`} x={x} y={y} width={end - x} height={1} fill={palette[ch]} />);
        x = end;
      }
    });
    return out;
  }, [grid, palette]);
  const w = grid[0].length, h = grid.length;
  return (
    <svg className={`sprite ${className}`} viewBox={`0 0 ${w} ${h}`} width={w * px} height={h * px}
         shapeRendering="crispEdges" role="img" aria-label={title} style={{ "--w": w * px + "px" }}>
      {title ? <title>{title}</title> : null}
      {rects}
    </svg>
  );
}

/* ------------------------------ Robot (AI) ------------------------------ */
const ROBOT_PAL = { K: "#1b1030", W: "#dbe7f5", B: "#4f9dde", D: "#35508a", G: "#3ddc84", Y: "#ffc857", R: "#e5484d", L: "#8fd0ff" };

const EYES = {
  open: ["KGGKKGGK", "KGGKKGGK"],
  blink: ["KKKKKKKK", "KGGKKGGK"],
  think: ["KGGKKGGK", "KKKKKKKK"],
};
const MOUTH = {
  closed: ["KGKKKKGK", "KKGGGGKK"],
  open: ["KKGGGGKK", "KKGGGGKK"],
  dots: ["KKKKKKKK", "KKGKGKGK"],
};

export function robotGrid({ eyes = "open", mouth = "closed", lit = true }) {
  const screen = (inner) => `..KB${inner}BK..`;
  return [
    lit ? ".......YY......." : ".......DD.......",
    ".......KK.......",
    "...KKKKKKKKKK...",
    "..KBBBBBBBBBBK..",
    screen("KKKKKKKK"),
    screen(EYES[eyes][0]),
    screen(EYES[eyes][1]),
    screen(MOUTH[mouth][0]),
    screen(MOUTH[mouth][1]),
    "..KBBBBBBBBBBK..",
    "...KKKKKKKKKK...",
    ".....KDDDDK.....",
    "..KKKKKKKKKKKK..",
    "..KWWWWWWWWWWK..",
    "..KWWGGWWRRWWK..",
    "..KWWWWWWWWWWK..",
    "..KKKKKKKKKKKK..",
    "...KDDK..KDDK...",
    "..KKKKK..KKKKK..",
  ];
}

/* ------------------------------ User ------------------------------ */
const USER_PAL = { K: "#1b1030", H: "#3b2417", S: "#f2b98f", E: "#1b1030", G: "#2fb36a", W: "#e8f6ee", P: "#2a3a6b", R: "#d94f5c" };

export function userGrid({ eyes = "open", mouth = "closed" }) {
  const face = (s) => `...K${s}K...`;
  return [
    ".....KKKKKK.....",
    "....KHHHHHHK....",
    "...KHHHHHHHHK...",
    face("HHSSSSHH"),
    face("HSSSSSSH"),
    face(eyes === "open" ? "SSESSESS" : "SSSSSSSS"),
    face(mouth === "open" ? "SSKRRKSS" : "SSSKKSSS"),
    "....KSSSSSSK....",
    ".....KSSSSK.....",
    "..KKGGGGGGGGKK..",
    ".KGGGGGGGGGGGGK.",
    ".KGGGWWGGWWGGGK.",
    ".KSGGGGGGGGGGSK.",
    ".KKGGGGGGGGGGKK.",
    "..KPPPPPPPPPPK..",
    "..KPPPPPPPPPPK..",
    "..KPPPKKKKPPPK..",
    "..KPPPK..KPPPK..",
    ".KKKKKK..KKKKKK.",
  ];
}

const GEAR = [
  "...KK...",
  ".K.YY.K.",
  "..KYYK..",
  "KYYKKYYK",
  "KYYKKYYK",
  "..KYYK..",
  ".K.YY.K.",
  "...KK...",
];

/** state: idle | thinking | talking */
export function Robot({ state = "idle", px = 10 }) {
  const [blink, setBlink] = useState(false);
  const [mouthOpen, setMouthOpen] = useState(false);
  const [lit, setLit] = useState(true);

  useEffect(() => {
    const id = setInterval(() => { setBlink(true); setTimeout(() => setBlink(false), 140); }, 3400);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (state !== "talking") { setMouthOpen(false); return; }
    const id = setInterval(() => setMouthOpen((v) => !v), 150);
    return () => clearInterval(id);
  }, [state]);
  useEffect(() => {
    const id = setInterval(() => setLit((v) => !v), state === "thinking" ? 280 : 900);
    return () => clearInterval(id);
  }, [state]);

  const grid = robotGrid({
    eyes: state === "thinking" ? "think" : blink ? "blink" : "open",
    mouth: state === "thinking" ? "dots" : mouthOpen ? "open" : "closed",
    lit,
  });
  return (
    <div className={`char robot is-${state}`}>
      {state === "thinking" && <Sprite grid={GEAR} palette={ROBOT_PAL} px={Math.max(3, px * 0.6)} className="gear" />}
      <Sprite grid={grid} palette={ROBOT_PAL} px={px} title="BDL-BOT, asisten AI" />
    </div>
  );
}

/** state: idle | typing | talking */
export function UserChar({ state = "idle", px = 10 }) {
  const [blink, setBlink] = useState(false);
  const [mouthOpen, setMouthOpen] = useState(false);
  useEffect(() => {
    const id = setInterval(() => { setBlink(true); setTimeout(() => setBlink(false), 140); }, 4100);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (state !== "talking") { setMouthOpen(false); return; }
    const id = setInterval(() => setMouthOpen((v) => !v), 150);
    return () => clearInterval(id);
  }, [state]);
  const grid = userGrid({ eyes: blink ? "blink" : "open", mouth: mouthOpen ? "open" : "closed" });
  return (
    <div className={`char user is-${state}`}>
      <Sprite grid={grid} palette={USER_PAL} px={px} title="Kamu" />
    </div>
  );
}
