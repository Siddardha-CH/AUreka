import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, BookOpenCheck, Calculator, ClipboardCheck, Download, FileSearch, FlaskConical, Gauge, GitCompareArrows, History, LayoutDashboard, RotateCcw, ShieldCheck } from "lucide-react";
import { api } from "./api";
import type { Case, Evaluation, Field } from "./types";
import { Btn, StatusPill } from "./components/ui";
import { EvidencePanel } from "./components/EvidencePanel";
import { Cockpit } from "./views/Cockpit";
import { Evidence } from "./views/Evidence";
import { Calculations } from "./views/Calculations";
import { Compliance } from "./views/Compliance";
import { Exceptions } from "./views/Exceptions";
import { Reconcile } from "./views/Reconcile";
import { Lab } from "./views/Lab";
import { Note } from "./views/Note";
import { Audit } from "./views/Audit";
import { EvaluationView } from "./views/EvaluationView";

const NAV = [
  { id: "cockpit", label: "Cockpit", icon: LayoutDashboard },
  { id: "evidence", label: "Evidence", icon: FileSearch },
  { id: "calc", label: "Calculations", icon: Calculator },
  { id: "compliance", label: "Policy & limits", icon: ShieldCheck },
  { id: "exceptions", label: "Exceptions", icon: AlertTriangle },
  { id: "reconcile", label: "Reconciliation", icon: GitCompareArrows },
  { id: "lab", label: "Robustness lab", icon: FlaskConical },
  { id: "note", label: "IC note", icon: BookOpenCheck },
  { id: "audit", label: "Audit trail", icon: History },
  { id: "evaluation", label: "Evaluation", icon: Gauge },
];

export default function App() {
  const [c, setC] = useState<Case | null>(null);
  const [ev, setEv] = useState<Evaluation | null>(null);
  const [mode, setMode] = useState<"pipeline" | "mock" | null>(null);
  const [warn, setWarn] = useState<string | null>(null);
  const seq = useRef(0);
  const [err, setErr] = useState("");
  // Deep links: #/evidence/pat_fy26, #/calc/pe_upper, #/compliance … so a reviewer can share exactly what they see.
  const initial = (() => { const [v, a] = location.hash.replace(/^#\/?/, "").split("/"); return { v: NAV.some((n) => n.id === v) ? v : "cockpit", a: a ? decodeURIComponent(a) : "" }; })();
  const [view, setView] = useState(initial.v);
  const [focus, setFocus] = useState(initial.v === "calc" && initial.a ? initial.a : "pe_upper");
  const pendingField = useRef(initial.v === "evidence" ? initial.a : "");
  const [field, setField] = useState<Field | null>(null);
  const [reviewerRaw, setReviewerRaw] = useState(() => localStorage.getItem("ol_reviewer") || "reviewer_01");
  const reviewerOk = /^[\w .@'-]{1,64}$/u.test(reviewerRaw.trim());
  const reviewer = reviewerOk ? reviewerRaw.trim() : "reviewer_01";
  useEffect(() => { if (reviewerOk) localStorage.setItem("ol_reviewer", reviewerRaw.trim()); }, [reviewerRaw, reviewerOk]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setField(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const load = useCallback(async () => {
    const mine = ++seq.current;                       // ignore responses that arrive after a newer request
    try {
      const [h, cs] = await Promise.all([api.health(), api.case("tonbo")]);
      if (mine !== seq.current) return;
      setMode(h.mode); setWarn(h.error ?? null); setC(cs); setErr("");
      setField((f) => {
        if (pendingField.current) { const id = pendingField.current; pendingField.current = ""; return cs.fields.find((x) => x.field_id === id) ?? null; }
        return f ? cs.fields.find((x) => x.field_id === f.field_id) ?? null : null;
      });
    } catch (e) { setErr((e as Error).message); }
    api.evaluation().then(setEv).catch(() => setEv(null));
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const arg = view === "calc" ? focus : view === "evidence" && field ? field.field_id : "";
    const next = `#/${view}${arg ? "/" + encodeURIComponent(arg) : ""}`;
    if (location.hash === next) return;
    const sameView = !location.hash || location.hash.replace(/^#\/?/, "").split("/")[0] === view;
    history[sameView ? "replaceState" : "pushState"](null, "", next);   // a new view is a Back step, a new selection is not
  }, [view, focus, field]);
  useEffect(() => {
    const onHash = () => {                              // Back/Forward and pasted links
      const [v, a] = location.hash.replace(/^#\/?/, "").split("/");
      if (!NAV.some((n) => n.id === v)) return;
      const arg = a ? decodeURIComponent(a) : "";
      if (v === "calc" && arg) setFocus(arg);
      setField(v === "evidence" && arg ? c?.fields.find((x) => x.field_id === arg) ?? null : null);
      setView(v);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [c]);

  const go = (v: string) => {
    if (v.startsWith("lineage:")) { setFocus(v.slice(8)); setView("calc"); } else setView(v);
  };
  const related = (id: string) => {
    if (!c) return;
    const f = c.fields.find((x) => x.field_id === id);
    if (f) { setView("evidence"); setField(f); return; }
    if (c.metrics.some((m) => m.metric_id === id)) { go(`lineage:${id}`); return; }
    if (c.compliance.some((t) => t.test_id === id)) { setView("compliance"); return; }
    if (c.reconciliation) setView("reconcile");
  };

  if (err) return (
    <div className="flex h-screen items-center justify-center p-8 text-center">
      <div><div className="text-lg font-bold">Cannot reach the OfferLedger API</div>
        <div className="mt-2 text-sm text-muted">{err}. Start it with <code className="rounded bg-gray-100 px-1">uvicorn app.main:app --port 8000</code> in <code>backend/</code>.</div></div>
    </div>
  );
  if (!c) return <div className="flex h-screen items-center justify-center text-sm text-muted">Loading case…</div>;
  const live = mode === "pipeline";

  return (
    <div className="flex h-screen overflow-hidden">
      <aside className="flex w-60 shrink-0 flex-col bg-ink bg-[radial-gradient(400px_300px_at_0%_0%,rgba(245,158,11,.10),transparent_70%),radial-gradient(300px_400px_at_100%_100%,rgba(47,111,219,.12),transparent_70%)] text-white">
        <div className="flex items-center gap-2.5 px-5 py-6">
          <img src="/favicon.svg" className="h-8 w-8" />
          <div><div className="text-lg font-semibold leading-none tracking-tight">OfferLedger</div><div className="mt-1 text-[10px] uppercase tracking-[.18em] text-white/50">AU Bank · DCM</div></div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map((n) => {
            const count = n.id === "exceptions" ? c.exceptions.length : n.id === "compliance" ? c.compliance.filter((t) => t.status === "MANUAL_REVIEW").length : 0;
            return (
              <button key={n.id} onClick={() => setView(n.id)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] transition duration-150 ${view === n.id ? "bg-white/[.09] font-semibold text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,.06)]" : "text-white/60 hover:bg-white/[.05] hover:text-white"}`}>
                <n.icon size={16} className={view === n.id ? "text-saffron" : ""} />
                <span className="flex-1 text-left">{n.label}</span>
                {count > 0 && <span className="num rounded-full bg-white/10 px-1.5 text-[11px] text-white/80">{count}</span>}
              </button>
            );
          })}
        </nav>
        <div className="m-3 rounded-xl border border-white/[.06] bg-white/[.04] p-3.5 text-[11px] leading-relaxed text-white/55">
          <div className="mb-1 font-semibold text-saffron">AI reads · Python calculates · a human decides</div>
          The system never writes the recommendation.
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-line/80 bg-white/80 px-6 py-3 backdrop-blur-md">
          <div className="min-w-0">
            <div className="truncate font-semibold tracking-tight">{c.issuer}</div>
            <div className="text-xs text-muted">{c.documents.length} source documents · {c.fields.length} values · {c.metrics.length} calculations</div>
          </div>
          <StatusPill status={c.overall_status} />
          <span title={live ? "Running the real pipeline on the local data package" : "Serving committed public demo data"}
            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${live ? "bg-teal/10 text-teal" : "bg-gray-100 text-muted"}`}>
            {live ? "● live pipeline" : "○ demo data"}
          </span>
          {mode === "mock" && (
            <button title="Discard all edits made on this shared demo" onClick={() => api.resetDemo().then(load).catch((e: Error) => setWarn(e.message))}
              className="flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs text-muted hover:text-ink"><RotateCcw size={12} />Reset demo</button>
          )}
          <div className="ml-auto flex items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs text-muted" title="Reviewer ID recorded on every action"><ClipboardCheck size={14} />
              <input aria-label="Reviewer ID" value={reviewerRaw} maxLength={64} onChange={(e) => setReviewerRaw(e.target.value)}
                className={`w-28 rounded-md border px-2 py-1 text-xs text-ink ${reviewerOk ? "border-line" : "border-coral bg-coral/5"}`} /></label>
            <Btn small tone="ghost" href={api.exportUrl(c.case_id, "working.xlsx")}><Download size={13} />Working</Btn>
            <Btn small tone="ghost" href={api.exportUrl(c.case_id, "ic-note.docx")}><Download size={13} />IC note</Btn>
            <Btn small tone="saffron" href={api.exportUrl(c.case_id, "ic-pack.zip")}><Download size={13} />IC pack</Btn>
          </div>
        </header>

        {warn && <div className="border-b border-saffron/40 bg-saffron/10 px-6 py-1.5 text-xs text-amber-800">{live ? "Attention" : "Serving demo data"}: {warn}</div>}
        <div className="flex min-h-0 flex-1">
          <main key={view} className="scroll-thin fade-in min-w-0 flex-1 overflow-y-auto p-6 lg:p-8">
            {view === "cockpit" && <Cockpit c={c} ev={ev} go={go} />}
            {view === "evidence" && <Evidence c={c} onOpen={setField} selected={field?.field_id} />}
            {view === "calc" && <Calculations c={c} focus={focus} setFocus={setFocus} onField={setField} />}
            {view === "compliance" && <Compliance c={c} live={live} reviewer={reviewer} refresh={load} />}
            {view === "exceptions" && <Exceptions c={c} onRelated={related} />}
            {view === "reconcile" && <Reconcile c={c} />}
            {view === "lab" && <Lab ev={ev} live={live} />}
            {view === "note" && <Note c={c} />}
            {view === "audit" && <Audit c={c} />}
            {view === "evaluation" && <EvaluationView ev={ev} />}
          </main>
          {field && (
            <aside className="pop w-[460px] shrink-0 border-l border-line bg-white shadow-[-16px_0_40px_-12px_rgba(11,22,40,.12)]">
              <EvidencePanel field={field} c={c} live={live} reviewer={reviewer} onChanged={load} onClose={() => setField(null)} />
            </aside>
          )}
        </div>
      </div>
    </div>
  );
}
