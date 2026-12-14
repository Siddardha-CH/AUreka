import { fmt } from "../format";
import type { Case, Field } from "../types";
import { Card } from "../components/ui";
import { Lineage } from "../components/Lineage";

export function Calculations({ c, focus, setFocus, onField }: { c: Case; focus: string; setFocus: (id: string) => void; onField: (f: Field) => void }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <Card title={`Calculated metrics · ${c.metrics.length} · Python Decimal`}>
        <div className="scroll-thin max-h-[70vh] space-y-1 overflow-y-auto pr-1">
          {c.metrics.map((m) => (
            <button key={m.metric_id} onClick={() => setFocus(m.metric_id)}
              className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition ${focus === m.metric_id ? "bg-ink text-white" : "hover:bg-gray-50"}`}>
              <span className="flex-1">{m.label}</span>
              {m.exception && <span className="text-xs text-coral">⚠</span>}
              <span className="num font-semibold">{fmt(m.value, m.unit)}</span>
            </button>
          ))}
        </div>
      </Card>
      <Card title="Lineage: every number traced to its source page">
        {focus ? <Lineage id={focus} c={c} onField={onField} /> : <div className="text-sm text-muted">Pick a metric.</div>}
        <p className="mt-4 text-xs text-muted">Orange = extracted from a document (click to see the page). Violet = calculated. Blue = reviewer input. The Excel export rebuilds each of these as a live formula and checks it against this engine.</p>
      </Card>
    </div>
  );
}
