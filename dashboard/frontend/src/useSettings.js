import { useEffect, useState } from "react";

const KEY = "bdl.settings.v1";
const DEFAULTS = { typing: true, speed: "normal", sound: false, reduceMotion: false };

export function useSettings() {
  const [s, setS] = useState(() => {
    try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return DEFAULTS; }
  });
  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* penyimpanan penuh/diblokir */ }
    document.documentElement.dataset.reduce = s.reduceMotion ? "1" : "0";
  }, [s]);
  return [s, (patch) => setS((cur) => ({ ...cur, ...patch }))];
}
