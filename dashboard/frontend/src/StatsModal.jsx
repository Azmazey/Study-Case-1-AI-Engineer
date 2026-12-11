import { useEffect, useState } from "react";
import { Modal } from "./Modal.jsx";
import { getSummary, CSV_URL } from "./api.js";
import { monthLabel, num, rupiah, humanize } from "./format.js";

function Bars({ data, fmt, color }) {
  const max = Math.max(1, ...data.map((d) => Number(d.value)));
  return (
    <div className="bars" role="img" aria-label={data.map((d) => `${d.label}: ${fmt(d.value)}`).join(", ")}>
      {data.map((d) => (
        <div className="bar-col" key={d.label}>
          <span className="bar-val">{fmt(d.value)}</span>
          <div className="bar" style={{ height: `${Math.max(4, (Number(d.value) / max) * 85)}%`, "--c": color }} />
          <span className="bar-lab">{d.label}</span>
        </div>
      ))}
    </div>
  );
}

function HBars({ data, color }) {
  const max = Math.max(1, ...data.map((d) => Number(d.value)));
  return (
    <div className="hbars">
      {data.map((d) => (
        <div className="hbar-row" key={d.label}>
          <span className="hbar-lab">{humanize(d.label)}</span>
          <div className="hbar-track"><div className="hbar" style={{ width: `${(Number(d.value) / max) * 100}%`, "--c": color }} /></div>
          <span className="hbar-val">{num(d.value)}</span>
        </div>
      ))}
    </div>
  );
}

export function StatsModal({ onClose }) {
  const [state, setState] = useState({ loading: true });
  useEffect(() => {
    let alive = true;
    getSummary()
      .then((data) => alive && setState({ data }))
      .catch((e) => alive && setState({ error: e.message }));
    return () => { alive = false; };
  }, []);

  const d = state.data;
  return (
    <Modal title="PAPAN STATISTIK LAB" onClose={onClose} wide>
      {state.loading && <p className="muted">Memuat data lab...</p>}
      {state.error && <p className="error-box">{state.error}</p>}
      {d && (
        <>
          <div className="cards">
            <div className="stat"><b>{num(d.cards.anggota_aktif)}</b><span>anggota aktif</span></div>
            <div className="stat"><b>{num(d.cards.total_kunjungan)}</b><span>total kunjungan</span></div>
            <div className="stat"><b>{num(d.cards.pengunjung_unik)}</b><span>pengunjung unik</span></div>
            <div className="stat gold"><b>{rupiah(d.cards.total_kas)}</b><span>{num(d.cards.transaksi_diterima)} transaksi diterima</span></div>
          </div>
          <p className="muted small-note">Penerimaan kas hanya menghitung transaksi berstatus diterima. Tidak ada data tagihan atau pengeluaran, jadi saldo dan tunggakan tidak bisa ditentukan. Semua data adalah data dummy.</p>

          <h3>Kunjungan per bulan</h3>
          <Bars data={d.visits_per_month.map((r) => ({ label: monthLabel(r.bulan), value: r.nilai }))} fmt={num} color="#4f9dde" />
          <h3>Penerimaan kas per bulan (waktu transaksi)</h3>
          <Bars data={d.kas_per_month.map((r) => ({ label: monthLabel(r.bulan), value: r.nilai }))} fmt={(v) => `${Math.round(v / 1000)}rb`} color="#3ddc84" />
          <h3>Kunjungan per tujuan</h3>
          <HBars data={d.visits_per_purpose.map((r) => ({ label: r.label, value: r.nilai }))} color="#ffc857" />

          <div className="modal-actions">
            <a className="px-btn" href={CSV_URL} download>UNDUH CSV</a>
            <span className="muted small-note">Data sampai {String(d.cards.data_hingga).slice(0, 10)}</span>
          </div>
        </>
      )}
    </Modal>
  );
}
