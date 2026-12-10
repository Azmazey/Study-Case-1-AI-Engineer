export const rupiah = (n) => "Rp" + Math.round(Number(n)).toLocaleString("id-ID");
export const num = (n) => Number(n).toLocaleString("id-ID");
export const humanize = (col) => col.replace(/_/g, " ");

const MONEY = /nominal|penerimaan|rupiah|(^|_)rp(_|$)|total_kas|total_bayar|total_uang/i;

export function cell(col, v) {
  if (v === null || v === undefined || v === "") return "-";
  if (typeof v === "number") return MONEY.test(col) ? rupiah(v) : num(v);
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T/.test(v)) return v.replace("T", " ").slice(0, 16);
  return String(v);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
export const monthLabel = (ym) => {
  const [y, m] = ym.split("-");
  return `${MONTHS[Number(m) - 1] ?? m} ${y.slice(2)}`;
};
