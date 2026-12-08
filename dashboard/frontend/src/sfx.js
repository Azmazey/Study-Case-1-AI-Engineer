// Efek suara 8-bit sederhana (WebAudio). Default mati; dinyalakan lewat Pengaturan.
let ctx;
function tone(freq, dur, type = "square", vol = 0.04, when = 0) {
  try {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    const t = ctx.currentTime + when;
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = type; o.frequency.setValueAtTime(freq, t);
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(ctx.destination);
    o.start(t); o.stop(t + dur);
  } catch { /* audio tidak tersedia */ }
}
export const sfx = {
  blip: () => tone(520 + Math.random() * 120, 0.04),
  send: () => { tone(440, 0.06); tone(660, 0.08, "square", 0.04, 0.06); },
  door: () => { tone(110, 0.35, "sawtooth", 0.05); tone(220, 0.25, "square", 0.04, 0.3); tone(660, 0.12, "square", 0.04, 0.6); },
  done: () => { tone(784, 0.07); tone(1046, 0.1, "square", 0.04, 0.08); },
};
