import { ago } from "../format";
import type { Case } from "../types";
import { Badge } from "../components/ui";

const TONE: Record<string, string> = { INGEST: "gray", EXTRACT: "violet", ACCEPT: "teal", EDIT: "saffron", REJECT: "coral", SET_PROPOSAL: "blue", EXPORT: "ink" };

export function Audit({ c }: { c: Case }) {
  return (
    <div className="relative space-y-2 pl-6">
      <div className="absolute bottom-2 left-2 top-2 w-px bg-line" />
      {[...c.audit].reverse().map((a) => (
        <div key={a.event_id} className="relative rounded-xl border border-line bg-white p-3 text-sm">
          <span className="absolute -left-[19px] top-4 h-2.5 w-2.5 rounded-full border-2 border-white bg-saffron ring-1 ring-line" />
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={TONE[a.action] ?? "gray"}>{a.action}</Badge>
            <span className="font-mono text-xs">{a.target}</span>
            <span className="ml-auto text-xs text-muted">{a.actor} · {ago(a.ts)}</span>
          </div>
          {(a.before || a.after) && <div className="num mt-1 text-xs"><span className="text-coral line-through">{a.before}</span> → <span className="font-semibold text-teal">{a.after}</span></div>}
          {a.note && <div className="mt-1 text-xs text-muted">{a.note}</div>}
        </div>
      ))}
    </div>
  );
}
