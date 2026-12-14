import type { ReactNode } from "react";
import type { Status } from "../types";

const STATUS: Record<string, { bg: string; fg: string; dot: string; label: string }> = {
  PASS: { bg: "bg-teal/10", fg: "text-teal", dot: "bg-teal", label: "Pass" },
  FAIL: { bg: "bg-coral/10", fg: "text-coral", dot: "bg-coral", label: "Fail" },
  CONDITIONAL: { bg: "bg-saffron/15", fg: "text-amber-700", dot: "bg-saffron", label: "Conditional" },
  MANUAL_REVIEW: { bg: "bg-blue/10", fg: "text-blue", dot: "bg-blue", label: "Manual review" },
};

export function StatusPill({ status, big }: { status: Status | string; big?: boolean }) {
  const s = STATUS[status] ?? { bg: "bg-gray-100", fg: "text-gray-600", dot: "bg-gray-400", label: status };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full ${s.bg} ${s.fg} font-semibold ${big ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs"}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {s.label}
    </span>
  );
}

const TONES: Record<string, string> = {
  gray: "bg-gray-100 text-gray-700", teal: "bg-teal/10 text-teal", coral: "bg-coral/10 text-coral",
  saffron: "bg-saffron/15 text-amber-700", blue: "bg-blue/10 text-blue", violet: "bg-violet/10 text-violet", ink: "bg-ink text-white",
};
export function Badge({ children, tone = "gray", title }: { children: ReactNode; tone?: keyof typeof TONES | string; title?: string }) {
  return <span title={title} className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${TONES[tone] ?? TONES.gray}`}>{children}</span>;
}

export const sevTone = (s: string) => (s === "HIGH" ? "coral" : s === "MEDIUM" ? "saffron" : "gray");

export function Card({ title, action, children, className = "" }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-white shadow-[0_1px_2px_rgba(14,26,43,.04)] ${className}`}>
      {title && (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <h3 className="text-[13px] font-semibold tracking-wide text-ink">{title}</h3>
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, accent = "ink", onClick }: { label: string; value: ReactNode; sub?: ReactNode; accent?: string; onClick?: () => void }) {
  const bar: Record<string, string> = { ink: "bg-ink", teal: "bg-teal", saffron: "bg-saffron", coral: "bg-coral", blue: "bg-blue", violet: "bg-violet" };
  return (
    <button onClick={onClick} disabled={!onClick}
      className="group relative overflow-hidden rounded-xl border border-line bg-white p-4 text-left transition enabled:hover:-translate-y-0.5 enabled:hover:shadow-md">
      <span className={`absolute inset-x-0 top-0 h-1 ${bar[accent] ?? bar.ink}`} />
      <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</div>
      <div className="num mt-1 text-2xl font-bold text-ink">{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </button>
  );
}

export function Btn({ children, onClick, tone = "ink", disabled, href, small, title }:
  { children: ReactNode; onClick?: () => void; tone?: "ink" | "ghost" | "teal" | "coral" | "saffron"; disabled?: boolean; href?: string; small?: boolean; title?: string }) {
  const tones = {
    ink: "bg-ink text-white hover:bg-ink-2", ghost: "bg-white text-ink border border-line hover:bg-gray-50",
    teal: "bg-teal text-white hover:opacity-90", coral: "bg-coral text-white hover:opacity-90", saffron: "bg-saffron text-ink hover:opacity-90",
  };
  const cls = `inline-flex items-center gap-1.5 rounded-lg font-semibold transition disabled:opacity-40 ${small ? "px-2.5 py-1 text-xs" : "px-3.5 py-2 text-sm"} ${tones[tone]}`;
  return href
    ? <a className={cls} href={href} title={title}>{children}</a>
    : <button className={cls} onClick={onClick} disabled={disabled} title={title}>{children}</button>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">{children}</div>;
}

export function Meter({ value, total, tone = "teal" }: { value: number; total: number; tone?: string }) {
  const pct = total ? Math.round((100 * value) / total) : 0;
  const bar: Record<string, string> = { teal: "bg-teal", saffron: "bg-saffron", coral: "bg-coral", blue: "bg-blue", violet: "bg-violet" };
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-gray-100">
      <div className={`h-full rounded-full ${bar[tone] ?? bar.teal} transition-all`} style={{ width: `${pct}%` }} />
    </div>
  );
}
