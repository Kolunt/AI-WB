/** Целые/денежные значения для UI. */
export function fmtNum(v, digits = 0) {
  if (v == null || v === "") return "—";
  if (typeof v === "number") {
    if (digits > 0) return (Math.round(v * 10 ** digits) / 10 ** digits).toLocaleString("ru-RU");
    return Math.round(v).toLocaleString("ru-RU");
  }
  return v;
}

/** Доля 0–1 (DRR, CTR, маржа) → проценты в UI. В API и policy остаётся доля. */
export function fmtRatioPct(v, digits = 2) {
  if (v == null || v === "" || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(digits)}%`;
}
