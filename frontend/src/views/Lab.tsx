import { useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { api } from "../api";
import type { Evaluation, LabResult } from "../types";
import { Badge, Btn, Card } from "../components/ui";

const DESC: Record<string, [string, string]> = {
  conflict_price_band: ["Conflicting fields", "NSE page says ₹710, the other sources say ₹700"],
  amended_anchor_price: ["Amended price band", "Anchor letter allocates at ₹720 above the band"],
  ofs_conflict: ["Conflicting fields", "RHP cover shows a different OFS share count"],
  missing_pl_page: ["Missing pages", "RHP P&L summary page removed"],
  scanned_pl_page: ["Scanned table", "P&L page supplied as an image: OCR must recover every value"],
  unit_trap: ["Unit mismatch", "Header says ₹ lakh instead of ₹ million"],
  rating_downgrade: ["Policy exception", "Rating BB+ below the BBB- floor"],
  negative_outlook: ["Policy exception", "Outlook Negative instead of Stable"],
  loss_year: ["Policy exception", "FY25 restated as a loss"],
  zero_eps: ["Calculation guard", "EPS 0.00: P/E must not divide by zero"],
  oversized_bid: ["Policy exception", "₹2,000 Cr bid breaches the ₹50 Cr allotment cap"],
  anchor_letter_missing: ["Missing document", "Anchor letter absent: fall back to exchange filing"],
};

export function Lab({ ev, live }: { ev: Evaluation | null; live: boolean }) {
  const [res, setRes] = useState<LabResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async () => { setBusy(true); setErr(""); try { setRes(await api.runLab()); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); } };
  const rows = res ? res.results.map((r) => ({ id: r.id, passed: r.passed, expected: r.expected, s: r.seconds }))
    : ev?.robustness?.scenarios.map((s) => ({ id: s.id, passed: s.passed, expected: "", s: null as number | null })) ?? [];
  const passed = rows.filter((r) => r.passed).length;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-4 rounded-2xl bg-ink p-6 text-white">
        <FlaskConical className="text-saffron" size={36} />
        <div className="flex-1">
          <div className="text-xs font-semibold uppercase tracking-[.2em] text-saffron">Robustness lab</div>
          <div className="text-2xl font-bold">{passed}/{rows.length} adversarial scenarios handled</div>
          <div className="text-sm text-white/70">The data document's adversarial cases, run as live mutations of the real Tonbo documents. Files on disk are never changed.</div>
        </div>
        <Btn tone="saffron" onClick={run} disabled={busy || !live} title={live ? "" : "Put the UC2 package in data/uc2 and restart the API"}><Play size={14} />{busy ? "Attacking…" : "Run live"}</Btn>
      </div>
      {!live && <div className="rounded-xl border border-saffron/40 bg-saffron/10 px-4 py-3 text-sm">
        <b>Demo mode: showing the last recorded run.</b> "Run live" attacks the real documents, which are not in the public repo. To enable it, unzip the UC2 package
        into <code>data/uc2</code> and restart the API. The badge in the header then reads "live pipeline".</div>}
      {err && <div className="text-sm text-coral">{err}</div>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {rows.map((r) => (
          <Card key={r.id}>
            <div className="flex items-start gap-2">
              <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white ${r.passed ? "bg-teal" : "bg-coral"}`}>{r.passed ? "✓" : "✗"}</span>
              <div className="flex-1">
                <Badge tone="violet">{DESC[r.id]?.[0] ?? r.id}</Badge>
                <div className="mt-1 text-sm font-semibold">{DESC[r.id]?.[1] ?? r.id}</div>
                {r.expected && <div className="mt-1 text-xs text-muted">Expected: {r.expected}</div>}
                {r.s != null && <div className="mt-1 text-[11px] text-muted">{r.s}s</div>}
              </div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
