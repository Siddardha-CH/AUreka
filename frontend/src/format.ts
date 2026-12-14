const inr = (n: number, dp = 2) => n.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });

export function fmt(value: string | null | undefined, unit: string): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (Number.isNaN(n)) return value;
  const neg = n < 0;
  const a = Math.abs(n);
  const s = (() => {
    switch (unit) {
      case "INR_CR": return `₹${inr(a)} Cr`;
      case "INR": return `₹${inr(a)}`;
      case "COUNT": return a.toLocaleString("en-IN", { maximumFractionDigits: 0 });
      case "PCT": return `${inr(a)}%`;
      case "X": return `${inr(a)}×`;
      default: return value;
    }
  })();
  return neg ? `(${s})` : s;
}

export const short = (s: string, n = 90) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
export const ago = (iso: string) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
