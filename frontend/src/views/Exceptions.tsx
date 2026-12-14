import { useState } from "react";
import type { Case } from "../types";
import { Badge, Empty, sevTone } from "../components/ui";

export function Exceptions({ c, onRelated }: { c: Case; onRelated: (id: string) => void }) {
  const kinds = [...new Set(c.exceptions.map((x) => x.kind))];
  const [k, setK] = useState<string>("all");
  const list = c.exceptions.filter((x) => k === "all" || x.kind === k);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {["all", ...kinds].map((x) => (
          <button key={x} onClick={() => setK(x)} className={`rounded-full px-3 py-1 text-xs font-semibold ${k === x ? "bg-ink text-white" : "border border-line bg-white"}`}>
            {x === "all" ? `All (${c.exceptions.length})` : `${x.replaceAll("_", " ").toLowerCase()} (${c.exceptions.filter((e) => e.kind === x).length})`}
          </button>
        ))}
      </div>
      {!list.length && <Empty>No exceptions.</Empty>}
      {list.map((x) => (
        <div key={x.exception_id} className="flex gap-3 rounded-xl border border-line bg-white p-4">
          <div className="flex w-28 shrink-0 flex-col gap-1"><Badge tone={sevTone(x.severity)}>{x.severity}</Badge><span className="text-[11px] font-semibold text-muted">{x.kind.replaceAll("_", " ")}</span></div>
          <div className="flex-1 text-sm text-ink/90">{x.message}
            {!!x.related.length && <div className="mt-2 flex flex-wrap gap-1">{x.related.map((r) =>
              <button key={r} onClick={() => onRelated(r)} className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[11px] hover:bg-saffron/20">{r}</button>)}</div>}
          </div>
        </div>
      ))}
    </div>
  );
}
