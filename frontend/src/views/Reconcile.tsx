import type { Case } from "../types";
import { Badge, Card, Empty } from "../components/ui";

const num = (v: string | null) => {
  if (v === null) return "—";
  const n = Number(v);
  return Number.isNaN(n) ? v : n.toLocaleString("en-IN", { maximumFractionDigits: 4 });
};

const TONE: Record<string, string> = { MATCH: "teal", ROUNDING: "blue", TRUNCATION: "saffron", METHOD_DIFF: "violet", MISMATCH: "coral", NOT_COMPARABLE: "gray" };

export function Reconcile({ c }: { c: Case }) {
  const r = c.reconciliation;
  if (!r) return <Empty>Reconciliation runs locally against the bank's validated working and prior note (confidential), so it is not part of the public demo data.</Empty>;
  if (r.error || !r.items.length) return <Empty>{r.error ? `Reconciliation could not run: ${r.error}.` : "No validated working or prior note was found to compare with."} The rest of the case is unaffected.</Empty>;
  return (
    <div className="space-y-5">
      <div className="grid gap-3 md:grid-cols-5">
        {Object.entries(r.summary).map(([k, v]) => (
          <div key={k} className="rounded-xl border border-line bg-white p-3"><div className="num text-2xl font-bold">{v}</div><Badge tone={TONE[k]}>{k.replace("_", " ").toLowerCase()}</Badge></div>
        ))}
      </div>
      <Card title={`Defects found in the reference files (${r.defects.length})`}>
        <div className="grid gap-3 md:grid-cols-2">
          {r.defects.map((d, i) => (
            <div key={i} className="rounded-lg border border-coral/30 bg-coral/5 p-3 text-sm">
              <div className="mb-1 flex gap-2"><Badge tone="coral">{d.kind.replaceAll("_", " ")}</Badge><span className="text-xs text-muted">{d.file}</span></div>
              {d.detail}
            </div>
          ))}
        </div>
      </Card>
      <Card title={`Engine vs bank's validated working and prior note (${r.items.length} values)`}>
        <table className="w-full text-sm">
          <thead><tr className="text-left text-[11px] uppercase tracking-wider text-muted"><th className="pb-2">Item</th><th className="pb-2 text-right">Engine</th><th className="pb-2 text-right">Reference</th><th className="pb-2 pl-4">Verdict</th><th className="pb-2">Why</th></tr></thead>
          <tbody>
            {r.items.map((it, i) => (
              <tr key={i} className="border-t border-line">
                <td className="py-1.5">{it.item}</td>
                <td className="num py-1.5 text-right">{num(it.ours)}</td>
                <td className="num py-1.5 text-right">{num(it.theirs)}</td>
                <td className="py-1.5 pl-4"><Badge tone={TONE[it.verdict]}>{it.verdict.replace("_", " ").toLowerCase()}</Badge></td>
                <td className="py-1.5 text-xs text-muted">{it.explanation}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
