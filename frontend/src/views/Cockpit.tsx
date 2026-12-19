import { AlertTriangle, CheckCircle2, Clock, FileCheck2, ShieldCheck } from "lucide-react";
import { fmt } from "../format";
import type { Case, Evaluation } from "../types";
import { Badge, Card, Meter, Stat, StatusPill, sevTone } from "../components/ui";

export function Cockpit({ c, ev, go }: { c: Case; ev: Evaluation | null; go: (v: string) => void }) {
  const F = (id: string) => c.fields.find((f) => f.field_id === id);
  const M = (id: string) => c.metrics.find((m) => m.metric_id === id);
  const v = (id: string) => (F(id) ?? M(id));
  const by = (s: string) => c.compliance.filter((t) => t.status === s).length;
  const concluded = c.compliance.filter((t) => t.status !== "MANUAL_REVIEW").length;
  const reviewed = c.fields.filter((f) => f.review !== "PENDING").length;
  const blockers = c.compliance.filter((t) => t.status === "MANUAL_REVIEW" || t.status === "FAIL");
  const high = c.exceptions.filter((x) => x.severity === "HIGH").length;

  return (
    <div className="space-y-5">
      <div className="relative overflow-hidden rounded-2xl bg-ink p-6 text-white">
        <div className="absolute -right-16 -top-16 h-64 w-64 rounded-full bg-saffron/20 blur-3xl" />
        <div className="absolute -bottom-20 left-1/3 h-56 w-56 rounded-full bg-teal/20 blur-3xl" />
        <div className="relative flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[.2em] text-saffron">{c.issue_type} · {c.stage}</div>
            <h1 className="mt-1 text-3xl font-bold">{c.issuer}</h1>
            <p className="mt-2 max-w-2xl text-sm text-white/70">
              {String(F("ofs_shares")?.value ? Number(F("ofs_shares")!.value).toLocaleString("en-IN") : "—")} shares offered at ₹{F("price_band_lower")?.value}–₹{F("price_band_upper")?.value} ·
              open {F("issue_open")?.value} → close {F("issue_close")?.value} · {F("brlms")?.value}
            </p>
          </div>
          <div className="text-right">
            <div className="text-xs uppercase tracking-wider text-white/60">Decision readiness</div>
            <div className="mt-1"><StatusPill status={c.overall_status} big /></div>
            <div className="mt-2 text-xs text-white/60">{concluded}/{c.compliance.length} checks concluded · {c.exceptions.length} exceptions</div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Issue size @ upper" value={fmt(v("issue_size_upper")?.value, "INR_CR")} sub="OFS only · fresh issue nil" accent="saffron" onClick={() => go("lineage:issue_size_upper")} />
        <Stat label="Post-issue mcap" value={fmt(v("mcap_upper")?.value, "INR_CR")} sub={`lower band ${fmt(v("mcap_lower")?.value, "INR_CR")}`} accent="teal" onClick={() => go("lineage:mcap_upper")} />
        <Stat label="P/E @ upper" value={fmt(v("pe_upper")?.value, "X")} sub={`FY26 diluted EPS ₹${F("diluted_eps_fy26")?.value}`} accent="violet" onClick={() => go("lineage:pe_upper")} />
        <Stat label="PAT FY26" value={fmt(F("pat_fy26")?.value, "INR_CR")} sub={`EBITDA margin ${fmt(v("ebitda_margin_fy26")?.value, "PCT")}`} accent="blue" onClick={() => go("lineage:ebitda_margin_fy26")} />
        <Stat label="Anchor book" value={fmt(v("anchor_value")?.value, "INR_CR")} sub={`${fmt(v("anchor_pct_offer")?.value, "PCT")} of offer`} accent="ink" onClick={() => go("lineage:anchor_value")} />
        <Stat label="Expected allotment" value={fmt(v("expected_allotment_cr")?.value, "INR_CR")} sub={`bid ₹${c.proposal?.application_cr} Cr @ ${c.proposal?.oversubscription}×`} accent="coral" onClick={() => go("compliance")} />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Policy & limits" action={<button className="text-xs font-semibold text-blue" onClick={() => go("compliance")}>open →</button>}>
          <div className="mb-3 grid grid-cols-2 gap-2">
            {(["PASS", "CONDITIONAL", "MANUAL_REVIEW", "FAIL"] as const).map((s) => (
              <div key={s} className="flex items-center justify-between rounded-lg bg-gray-50 px-2.5 py-1.5"><StatusPill status={s} /><span className="num text-lg font-bold">{by(s)}</span></div>
            ))}
          </div>
          <div className="space-y-1.5">
            {blockers.map((t) => (
              <div key={t.test_id} className="flex items-center gap-2 text-sm"><AlertTriangle size={14} className="text-blue" /><span className="flex-1">{t.rule}</span><StatusPill status={t.status} /></div>
            ))}
            {!blockers.length && <div className="flex items-center gap-2 text-sm text-teal"><CheckCircle2 size={16} />No blockers</div>}
          </div>
        </Card>

        <Card title="Exceptions" action={<button className="text-xs font-semibold text-blue" onClick={() => go("exceptions")}>open →</button>}>
          <div className="mb-3 flex items-baseline gap-2"><span className="num text-3xl font-bold">{c.exceptions.length}</span><span className="text-sm text-muted">open · {high} high</span></div>
          <div className="space-y-2">
            {c.exceptions.slice(0, 5).map((x) => (
              <div key={x.exception_id} className="flex gap-2 text-xs"><Badge tone={sevTone(x.severity)}>{x.severity}</Badge><span className="line-clamp-2 text-ink/80">{x.message}</span></div>
            ))}
          </div>
        </Card>

        <Card title="Assurance">
          <div className="space-y-3 text-sm">
            <Row icon={<FileCheck2 size={15} className="text-teal" />} label="Values with page citation" value={`${c.fields.filter((f) => f.citations.length).length}/${c.fields.length}`} />
            <Row icon={<ShieldCheck size={15} className="text-violet" />} label="Robustness lab" value={ev?.robustness ? `${ev.robustness.passed}/${ev.robustness.total} scenarios` : "—"} onClick={() => go("lab")} />
            <Row icon={<CheckCircle2 size={15} className="text-blue" />} label="Reviewed by a human" value={`${reviewed}/${c.fields.length} values`} />
            <Meter value={reviewed} total={c.fields.length} tone="blue" />
            <Row icon={<Clock size={15} className="text-saffron" />} label="Machine time, end to end" value={ev ? `${ev.productivity.end_to_end_s} s` : "—"} onClick={() => go("evaluation")} />
            <Row icon={<Clock size={15} className="text-teal" />} label="Human review, timed"
              value={c.review_clock ? `${c.review_clock.minutes} min · ${c.review_clock.actions} action${c.review_clock.actions === 1 ? "" : "s"}${c.review_clock.exported ? " · exported" : ""}` : "starts at first review"}
              onClick={() => go("audit")} />
            {c.reconciliation && <Row icon={<AlertTriangle size={15} className="text-coral" />} label="Defects found in bank's sample" value={`${c.reconciliation.defects.length}`} onClick={() => go("reconcile")} />}
          </div>
        </Card>
      </div>
    </div>
  );
}

function Row({ icon, label, value, onClick }: { icon: React.ReactNode; label: string; value: string; onClick?: () => void }) {
  return (
    <button onClick={onClick} disabled={!onClick} className="flex w-full items-center gap-2 text-left enabled:hover:text-blue">
      {icon}<span className="flex-1 text-ink/80">{label}</span><span className="num font-semibold">{value}</span>
    </button>
  );
}
