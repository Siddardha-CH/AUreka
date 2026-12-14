import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { fmt } from "../format";
import type { Case, Field } from "../types";
import { Badge } from "../components/ui";

export function Evidence({ c, onOpen, selected }: { c: Case; onOpen: (f: Field) => void; selected?: string }) {
  const [q, setQ] = useState("");
  const [only, setOnly] = useState<"all" | "conflict" | "pending" | "multi">("all");
  const groups = useMemo(() => {
    const fs = c.fields.filter((f) =>
      (!q || (f.label + f.field_id + (f.value ?? "")).toLowerCase().includes(q.toLowerCase())) &&
      (only === "all" || (only === "conflict" && f.conflict) || (only === "pending" && f.review === "PENDING") || (only === "multi" && f.citations.length > 1)));
    const m = new Map<string, Field[]>();
    fs.forEach((f) => m.set(f.section, [...(m.get(f.section) ?? []), f]));
    return [...m.entries()];
  }, [c, q, only]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative">
          <Search size={15} className="absolute left-2.5 top-2.5 text-muted" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="search fields" className="w-64 rounded-lg border border-line bg-white py-2 pl-8 pr-3 text-sm" />
        </div>
        {(["all", "multi", "conflict", "pending"] as const).map((k) => (
          <button key={k} onClick={() => setOnly(k)} className={`rounded-full px-3 py-1 text-xs font-semibold ${only === k ? "bg-ink text-white" : "bg-white text-ink border border-line"}`}>
            {k === "all" ? "All" : k === "multi" ? "Cross-checked" : k === "conflict" ? "Conflicts" : "Not reviewed"}
          </button>
        ))}
        <span className="ml-auto text-xs text-muted">{c.fields.length} values · click any row to see its source page</span>
      </div>
      {groups.map(([sec, fs]) => (
        <div key={sec} className="overflow-hidden rounded-xl border border-line bg-white">
          <div className="bg-gray-50 px-4 py-2 text-[11px] font-bold uppercase tracking-wider text-muted">{sec}</div>
          <table className="w-full text-sm">
            <tbody>
              {fs.map((f) => {
                const ct = f.citations[0];
                const d = c.documents.find((x) => x.doc_id === ct?.doc_id);
                return (
                  <tr key={f.field_id} onClick={() => onOpen(f)}
                    className={`cursor-pointer border-t border-line transition hover:bg-saffron/5 ${selected === f.field_id ? "bg-saffron/10" : ""}`}>
                    <td className="w-[38%] px-4 py-2">{f.label}{f.critical && <span className="ml-1 text-coral" title="critical field">•</span>}</td>
                    <td className={`num px-2 py-2 text-right font-semibold ${f.review === "REJECTED" ? "text-muted line-through" : ""}`}>{fmt(f.value, f.unit)}</td>
                    <td className="px-4 py-2 text-xs text-muted">{ct ? `${d?.doc_type === "RHP" ? "RHP" : d?.name.replace(/\.pdf$/i, "").slice(0, 26)} · p.${ct.page}` : "—"}</td>
                    <td className="px-2 py-2 text-right">
                      <div className="flex justify-end gap-1">
                        {f.citations.length > 1 && <Badge tone={f.conflict ? "coral" : "teal"}>{f.conflict ? "conflict" : `${f.citations.length} sources agree`}</Badge>}
                        {f.review !== "PENDING" && <Badge tone={f.review === "REJECTED" ? "coral" : "blue"}>{f.review.toLowerCase()}</Badge>}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}
