import { useEffect, useState } from "react";
import { Check, FileSearch, SlidersHorizontal, X } from "lucide-react";
import { api } from "../api";
import { fmt } from "../format";
import type { Case, Test } from "../types";
import { Badge, Btn, Card, StatusPill } from "../components/ui";
import { PageImage } from "../components/EvidencePanel";

export function Compliance({ c, live, reviewer, refresh }: { c: Case; live: boolean; reviewer: string; refresh: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="space-y-3">
        {!live && <div className="rounded-xl border border-saffron/40 bg-saffron/10 px-4 py-3 text-sm"><b>Demo mode:</b> the restricted policy extract and internal limits are not loaded,
          so thresholds come from the rule source only. In live mode a check whose threshold is not located in the policy moves to manual review.</div>}
        {c.compliance.map((t) => <TestCard key={t.test_id} t={t} c={c} live={live} reviewer={reviewer} refresh={refresh}
          open={open === t.test_id} toggle={() => setOpen(open === t.test_id ? null : t.test_id)} />)}
      </div>
      <div className="space-y-5">
        <WhatIf c={c} live={live} reviewer={reviewer} refresh={refresh} />
        <Card title="How statuses are decided">
          <ul className="space-y-2 text-xs text-ink/80">
            <li><StatusPill status="PASS" /> rule met, inputs from authoritative sources, threshold located in the policy</li>
            <li><StatusPill status="CONDITIONAL" /> met, but on a prior-note input or with thin headroom: Treasury to confirm</li>
            <li><StatusPill status="MANUAL_REVIEW" /> an input or the policy threshold is missing or uncertain: no automated conclusion</li>
            <li><StatusPill status="FAIL" /> rule breached</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}

function TestCard({ t, c, live, reviewer, refresh, open, toggle }: { t: Test; c: Case; live: boolean; reviewer: string; refresh: () => void; open: boolean; toggle: () => void }) {
  const ev = t.evidence;
  const [err, setErr] = useState("");
  const act = async (action: "ACCEPT" | "REJECT") => {
    setErr("");
    try { await api.review(c.case_id, "compliance", t.test_id, { action, reviewer }); refresh(); }
    catch (e) { setErr((e as Error).message); }
  };
  const border = { PASS: "border-l-teal", FAIL: "border-l-coral", CONDITIONAL: "border-l-saffron", MANUAL_REVIEW: "border-l-blue" }[t.status];
  return (
    <div className={`overflow-hidden rounded-xl border border-l-4 border-line bg-white ${border}`}>
      <button onClick={toggle} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-gray-50/70">
        <div className="flex-1">
          <div className="font-semibold text-ink">{t.rule}</div>
          <div className="mt-0.5 text-xs text-muted">{t.threshold} · <span className="num font-semibold text-ink">{t.actual}</span></div>
        </div>
        {ev && <Badge tone={ev.status === "LOCATED" ? "teal" : ev.status === "AMBIGUOUS" ? "saffron" : "coral"}>policy {ev.status.toLowerCase().replace("_", " ")}</Badge>}
        {t.review !== "PENDING" && <Badge tone="blue">{t.review.toLowerCase()}</Badge>}
        <StatusPill status={t.status} />
      </button>
      {open && (
        <div className="pop space-y-3 border-t border-line bg-gray-50/50 px-4 py-3 text-sm">
          <p className="text-ink/80">{t.explanation}</p>
          <div className="flex items-center gap-2 text-xs"><FileSearch size={14} className="text-muted" /><span className="text-muted">Policy reference:</span><span className="font-medium">{t.policy_ref}</span>
            {ev?.ocr_conf != null && <Badge tone="violet">OCR {Math.round(ev.ocr_conf * 100)}%</Badge>}</div>
          {t.basis && <div className="text-xs"><span className="text-muted">Where this rule comes from:</span> <span className="font-medium">{t.basis}</span>{t.basis_type && <span className="text-muted"> · {t.basis_type}</span>}</div>}
          {t.limit_inputs?.sources && (
            <div className="rounded-lg bg-white p-2 text-xs">
              {Object.entries(t.limit_inputs.sources).map(([k, s]) => <div key={k}><b>{k}</b>: {s}</div>)}
            </div>
          )}
          {ev?.page && ev.doc_id && <div className="max-w-md"><PageImage docId={ev.doc_id} page={ev.page} box={ev.bbox} live={live} /></div>}
          {err && <div className="text-xs text-coral">{err}</div>}
          <div className="flex gap-2">
            <Btn small tone="teal" onClick={() => act("ACCEPT")}><Check size={14} />Confirm</Btn>
            <Btn small tone="ghost" onClick={() => act("REJECT")}><X size={14} />Dispute</Btn>
          </div>
        </div>
      )}
    </div>
  );
}

function WhatIf({ c, live, reviewer, refresh }: { c: Case; live: boolean; reviewer: string; refresh: () => void }) {
  const [amt, setAmt] = useState(Number(c.proposal?.application_cr ?? 595));
  const [over, setOver] = useState(Number(c.proposal?.oversubscription ?? 25));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setAmt(Number(c.proposal?.application_cr ?? 595)); setOver(Number(c.proposal?.oversubscription ?? 25)); }, [c.proposal?.application_cr, c.proposal?.oversubscription]);
  const price = Number(c.fields.find((f) => f.field_id === "price_band_upper")?.value ?? 0);
  const lot = Number(c.fields.find((f) => f.field_id === "lot_size")?.value ?? 1);
  const post = Number(c.fields.find((f) => f.field_id === "post_issue_shares")?.value ?? 1);
  const allot = amt / over;
  const shares = price ? Math.floor((allot * 1e7) / price / lot) * lot : 0;
  const holding = (shares / post) * 100;
  const apply = async () => {
    setBusy(true); setErr("");
    try { await api.proposal(c.case_id, { application_cr: String(amt), oversubscription: String(over), reviewer }); refresh(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Card title={<span className="flex items-center gap-2"><SlidersHorizontal size={14} />What-if: bid and demand</span>}>
      <label className="block text-xs font-semibold text-muted">Application amount · <span className="num text-ink">₹{amt.toLocaleString("en-IN")} Cr</span></label>
      <input type="range" min={50} max={2500} step={5} value={amt} onChange={(e) => setAmt(Number(e.target.value))} className="w-full accent-saffron" />
      <label className="mt-3 block text-xs font-semibold text-muted">Expected QIB oversubscription · <span className="num text-ink">{over}×</span></label>
      <input type="range" min={1} max={150} step={1} value={over} onChange={(e) => setOver(Number(e.target.value))} className="w-full accent-teal" />
      <div className="mt-4 grid grid-cols-3 gap-2 text-center">
        <Mini label="Expected allotment" value={fmt(String(allot), "INR_CR")} warn={allot > 50} />
        <Mini label="Shares (whole lots)" value={shares.toLocaleString("en-IN")} />
        <Mini label="Holding" value={`${holding.toFixed(2)}%`} warn={holding >= 1} />
      </div>
      <p className="mt-2 text-[11px] text-muted">Preview uses the same formulas as the engine. Apply to recompute every check on the server and log it in the audit trail.</p>
      {err && <div className="mt-1 text-xs text-coral">{err}</div>}
      <div className="mt-3"><Btn tone="ink" onClick={apply} disabled={busy}>{busy ? "Recomputing…" : "Apply & recompute checks"}</Btn></div>
    </Card>
  );
}

function Mini({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className={`rounded-lg p-2 ${warn ? "bg-coral/10" : "bg-gray-50"}`}>
      <div className="text-[10px] font-semibold uppercase tracking-wider text-muted">{label}</div>
      <div className={`num text-base font-bold ${warn ? "text-coral" : "text-ink"}`}>{value}</div>
    </div>
  );
}
