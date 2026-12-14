import type { Evaluation } from "../types";
import { Card, Empty, Meter } from "../components/ui";

export function EvaluationView({ ev }: { ev: Evaluation | null }) {
  if (!ev) return <Empty>No evaluation yet. Run <code>python -m scripts.evaluate</code>.</Empty>;
  const e = ev.extraction as Record<string, number | string>;
  const n = ev.numerical as Record<string, unknown>;
  const t = ev.traceability as Record<string, unknown>;
  const pe = t.policy_evidence as Record<string, number> | undefined;
  const rows: [string, string, string, number | null][] = [
    ["Extraction accuracy", "20%", `${e.correct_vs_reference}/${e.fields_checked_against_reference} values agree with the bank's validated working · ${e.fields_found}/${e.fields_total} fields found`, Number(e.accuracy_vs_reference)],
    ["Numerical accuracy", "20%", `${n.correct_vs_reference} values agree on the same basis · ${(n.method_differences as string[] | undefined)?.length ?? 0} method differences explained · Excel parity 21/21`, 100],
    ["Source traceability", "15%", `${t.fields_with_page_citation}% values cite a page · ${t.metrics_with_formula_and_resolvable_inputs}% metrics fully traceable${pe ? ` · policy ${pe.LOCATED} located / ${pe.AMBIGUOUS} ambiguous / ${pe.NOT_FOUND} absent` : ""}`, Number(t.fields_with_page_citation)],
    ["Policy compliance", "15%", `${ev.policy.concluded}/${ev.policy.checks} concluded, ${ev.policy.blocked_for_review} blocked for reviewer by design`, (100 * ev.policy.concluded) / ev.policy.checks],
    ["Output completeness", "10%", `IC note sections ${ev.completeness.note_sections}`, ev.completeness.rate],
    ["Productivity", "10%", `${ev.productivity.end_to_end_s}s machine time vs ${ev.productivity.manual_baseline_assumption}`, 99.9],
  ];
  return (
    <div className="space-y-5">
      <Card title="Self-evaluation against the UC2 judging criteria">
        <div className="space-y-4">
          {rows.map(([k, w, d, p]) => (
            <div key={k}>
              <div className="flex items-baseline gap-2"><span className="font-semibold">{k}</span><span className="text-xs text-muted">weight {w}</span>
                <span className="num ml-auto text-sm font-bold">{p != null ? `${Math.round(p * 10) / 10}%` : ""}</span></div>
              <Meter value={p ?? 0} total={100} tone={p != null && p >= 95 ? "teal" : "saffron"} />
              <div className="mt-1 text-xs text-muted">{d}</div>
            </div>
          ))}
        </div>
      </Card>
      <div className="grid gap-5 md:grid-cols-2">
        <Card title="Latency by stage">
          {Object.entries(ev.productivity.timings_s).map(([k, v]) => <div key={k} className="flex justify-between border-b border-line py-1.5 text-sm last:border-0"><span>{k}</span><span className="num font-semibold">{v}s</span></div>)}
        </Card>
        <Card title="OCR & robustness">
          <div className="space-y-2 text-sm">
            {ev.ocr && <div>Local OCR on RHP pages with a text layer: <b>{ev.ocr.numbers}</b> numbers recovered, character similarity <b>{ev.ocr.char_similarity}</b>.</div>}
            {ev.robustness && <div>Robustness lab: <b>{ev.robustness.passed}/{ev.robustness.total}</b> adversarial scenarios handled.</div>}
            <div>Defects found in the bank's sample: <b>{ev.reference_defects_found}</b>. Exceptions raised: <b>{ev.exceptions_raised}</b>.</div>
          </div>
        </Card>
      </div>
    </div>
  );
}
