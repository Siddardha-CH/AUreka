import { Download, Sparkles } from "lucide-react";
import { api } from "../api";
import type { Case } from "../types";
import { Badge, Btn, Card } from "../components/ui";

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
// Text comes from PDFs: escape first, then allow only **bold** and _italic_.
const md = (s: string) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|\s)_(.+?)_(?=\s|$|[.,;])/g, "$1<i>$2</i>");

export function Note({ c }: { c: Case }) {
  const es = c.executive_summary;
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
      <div className="space-y-4 rounded-2xl border border-line bg-white p-8 shadow-sm">
        <div className="rounded-md bg-saffron/10 px-3 py-1.5 text-center text-[11px] font-semibold text-amber-800">DRAFT · decision support only · every figure cites its source · reviewer validation required</div>
        <div className="grid grid-cols-[90px_1fr] gap-y-1 text-sm">
          <span className="text-muted">To</span><span>Investment Committee</span>
          <span className="text-muted">From</span><span>Treasury Front Office</span>
          <span className="text-muted">Subject</span><span className="font-semibold">Approval for investment in IPO of {c.issuer}</span>
        </div>
        <h2 className="border-b border-line pb-1 text-sm font-bold uppercase tracking-wider">Executive summary
          {es && <Badge tone={es.mode === "ai" ? "violet" : "gray"}>{es.mode === "ai" ? <><Sparkles size={11} /> AI draft · number-guarded</> : "verbatim RHP extract"}</Badge>}</h2>
        {es?.sections.filter((s) => s.sentences.length).map((s) => (
          <div key={s.id}>
            <div className="text-sm font-semibold">{s.title}</div>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-ink/85">
              {s.sentences.map((x, i) => <li key={i}>{x.text} <span className="text-[11px] text-muted">[RHP p.{x.page}]</span></li>)}
            </ul>
          </div>
        ))}
        {c.ic_note.map((s) => (
          <div key={s.section_id}>
            <h2 className="border-b border-line pb-1 text-sm font-bold uppercase tracking-wider">{s.title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-ink/85" dangerouslySetInnerHTML={{ __html: md(s.body) }} />
          </div>
        ))}
      </div>
      <div className="space-y-4">
        <Card title="Export">
          <div className="flex flex-col gap-2">
            <Btn href={api.exportUrl(c.case_id, "ic-note.docx")}><Download size={14} />IC Note (.docx)</Btn>
            <Btn tone="ghost" href={api.exportUrl(c.case_id, "working.xlsx")}><Download size={14} />IPO Working (.xlsx)</Btn>
            <Btn tone="saffron" href={api.exportUrl(c.case_id, "ic-pack.zip")}><Download size={14} />Full IC pack (.zip)</Btn>
          </div>
          <p className="mt-3 text-[11px] text-muted">The pack holds the note, the working, exception, compliance, audit and field CSVs, and a SHA-256 manifest.</p>
        </Card>
        {es && es.rejected.length > 0 && <Card title="Guard rejections"><div className="text-xs text-muted">{es.rejected.length} AI sentences dropped: numbers not on the cited page.</div></Card>}
      </div>
    </div>
  );
}
