import { ChevronRight, FileText, Sigma, UserRound } from "lucide-react";
import { fmt } from "../format";
import type { Case, Field } from "../types";

export function Lineage({ id, c, onField, depth = 0 }: { id: string; c: Case; onField: (f: Field) => void; depth?: number }) {
  const m = c.metrics.find((x) => x.metric_id === id);
  const f = c.fields.find((x) => x.field_id === id);
  if (depth > 6) return null;
  if (f) {
    const ct = f.citations[0];
    const d = c.documents.find((x) => x.doc_id === ct?.doc_id);
    return (
      <button onClick={() => onField(f)} className="flex w-full items-center gap-2 rounded-lg border border-line bg-white px-3 py-2 text-left hover:border-saffron hover:bg-saffron/5">
        <FileText size={14} className="shrink-0 text-saffron" />
        <span className="flex-1 text-sm">{f.label}</span>
        <span className="num text-sm font-semibold">{fmt(f.value, f.unit)}</span>
        <span className="rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-muted">{d?.doc_type === "RHP" ? "RHP" : d?.name.replace(/\.pdf$/i, "").slice(0, 18)} p.{ct?.page}</span>
      </button>
    );
  }
  if (m) {
    return (
      <div className={depth ? "" : "pop"}>
        <div className={`flex items-center gap-2 rounded-lg px-3 py-2 ${depth ? "border border-violet/30 bg-violet/5" : "bg-ink text-white"}`}>
          <Sigma size={14} className={depth ? "text-violet" : "text-saffron"} />
          <span className="flex-1 text-sm font-semibold">{m.label}</span>
          <span className="num text-sm font-bold">{fmt(m.value, m.unit)}</span>
        </div>
        <div className={`ml-3 mt-1 border-l-2 border-dashed pl-4 ${depth ? "border-violet/30" : "border-saffron/50"}`}>
          <div className="my-1.5 flex items-center gap-1 font-mono text-[11px] text-muted"><ChevronRight size={12} />{m.formula}</div>
          {m.exception && <div className="mb-1 text-xs text-coral">⚠ {m.exception}</div>}
          <div className="space-y-1.5 pb-1">
            {m.inputs.map((inp) => <Lineage key={inp} id={inp} c={c} onField={onField} depth={depth + 1} />)}
          </div>
        </div>
      </div>
    );
  }
  const label = id.startsWith("proposed_") || id === "expected_oversubscription"
    ? `Reviewer input: ${id === "proposed_application_cr" ? "application amount" : "expected oversubscription"}` : id;
  return (
    <div className="flex items-center gap-2 rounded-lg border border-blue/30 bg-blue/5 px-3 py-2 text-sm">
      <UserRound size={14} className="text-blue" /> {label}
      {id === "proposed_application_cr" && c.proposal && <span className="ml-auto num font-semibold">₹{c.proposal.application_cr} Cr</span>}
      {id === "expected_oversubscription" && c.proposal && <span className="ml-auto num font-semibold">{c.proposal.oversubscription}×</span>}
    </div>
  );
}
