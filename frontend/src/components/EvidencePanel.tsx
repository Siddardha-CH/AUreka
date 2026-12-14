import { useEffect, useState } from "react";
import { Check, FileSearch, Pencil, X, ZoomIn } from "lucide-react";
import { api } from "../api";
import { fmt } from "../format";
import type { Case, Field } from "../types";
import { Badge, Btn } from "./ui";

export function PageImage({ docId, page, q, ctx, box, live }: { docId: string; page: number; q?: string; ctx?: string; box?: number[] | null; live: boolean }) {
  const [err, setErr] = useState(false);
  const [zoom, setZoom] = useState(false);
  useEffect(() => setErr(false), [docId, page, q]);
  if (!live || err) return null;
  const url = api.pageUrl(docId, page, { q, ctx, box });
  return (
    <>
      <button onClick={() => setZoom(true)} aria-label="Zoom source page" className="group relative block w-full overflow-hidden rounded-lg border border-line bg-white">
        <img src={url} onError={() => setErr(true)} alt={`${docId} page ${page}`} className="w-full" loading="lazy" />
        <span className="absolute right-2 top-2 rounded-md bg-ink/80 p-1 text-white opacity-0 transition group-hover:opacity-100"><ZoomIn size={14} /></span>
      </button>
      {zoom && (
        <div role="dialog" aria-label="Source page" tabIndex={-1} ref={(el) => el?.focus()} onKeyDown={(e) => e.key === "Escape" && setZoom(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/70 p-6" onClick={() => setZoom(false)}>
          <img src={api.pageUrl(docId, page, { q, ctx, box }) + "&dpi=170"} className="max-h-full max-w-full rounded-lg shadow-2xl" />
        </div>
      )}
    </>
  );
}

export function EvidencePanel({ field, c, live, reviewer, onChanged, onClose }:
  { field: Field; c: Case; live: boolean; reviewer: string; onChanged: () => void; onClose: () => void }) {
  const [i, setI] = useState(0);
  const [editing, setEditing] = useState(false);
  const [val, setVal] = useState(field.value ?? "");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { setI(0); setEditing(false); setVal(field.value ?? ""); setComment(""); setErr(""); }, [field.field_id]);
  const cite = field.citations[i];
  const doc = c.documents.find((d) => d.doc_id === cite?.doc_id);

  const act = async (action: "ACCEPT" | "EDIT" | "REJECT") => {
    setBusy(true); setErr("");
    try {
      await api.review(c.case_id, "fields", field.field_id, { action, reviewer, value: action === "EDIT" ? val : undefined, comment: comment || undefined });
      setEditing(false); onChanged();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="pop flex h-full flex-col">
      <div className="flex items-start justify-between gap-2 border-b border-line p-4">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">{field.section}{field.period ? ` · ${field.period}` : ""}</div>
          <div className="text-base font-bold text-ink">{field.label}</div>
          <div className={`num mt-1 text-2xl font-bold ${field.review === "REJECTED" ? "text-muted line-through" : "text-ink"}`}>{fmt(field.value, field.unit)}</div>
          {field.review === "REJECTED" && <div className="text-xs font-semibold text-coral">Excluded from every calculation until a reviewer supplies a value.</div>}
          <div className="mt-1 flex flex-wrap gap-1.5">
            <Badge tone={field.confidence >= 0.9 ? "teal" : field.confidence >= 0.7 ? "saffron" : "coral"}>confidence {Math.round(field.confidence * 100)}%</Badge>
            {field.conflict && <Badge tone="coral">sources disagree</Badge>}
            <Badge tone={field.review === "PENDING" ? "gray" : field.review === "REJECTED" ? "coral" : "teal"}>{field.review.toLowerCase()}</Badge>
            {field.citations.length > 1 && <Badge tone="blue">{field.citations.length} sources</Badge>}
          </div>
        </div>
        <button onClick={onClose} aria-label="Close evidence panel" className="rounded-md p-1 text-muted hover:bg-gray-100"><X size={18} /></button>
      </div>

      <div className="scroll-thin flex-1 space-y-3 overflow-y-auto p-4">
        {field.citations.length > 1 && (
          <div className="flex flex-wrap gap-1.5">
            {field.citations.map((ct, k) => {
              const d = c.documents.find((x) => x.doc_id === ct.doc_id);
              return (
                <button key={k} onClick={() => setI(k)}
                  className={`rounded-md border px-2 py-1 text-xs ${k === i ? "border-ink bg-ink text-white" : "border-line bg-white hover:bg-gray-50"}`}>
                  {k === 0 && "★ "}{d?.doc_type === "RHP" ? "RHP" : d?.name.replace(/\.pdf$/i, "").slice(0, 22)} p.{ct.page}
                  <span className="ml-1 opacity-70">“{ct.raw}”</span>
                </button>
              );
            })}
          </div>
        )}
        {cite ? (
          <>
            <div className="flex items-center gap-2 text-xs text-muted">
              <FileSearch size={14} />
              <span className="font-semibold text-ink">{doc?.name ?? cite.doc_id}</span>
              <span>page {cite.page}</span>
              {doc && <Badge tone="violet">rank {doc.source_rank}</Badge>}
              {i === 0 && field.citations.length > 1 && <Badge tone="teal">chosen: highest authority</Badge>}
            </div>
            <blockquote className="rounded-lg border-l-4 border-saffron bg-saffron/5 p-3 font-mono text-xs leading-relaxed text-ink">{cite.snippet}</blockquote>
            <PageImage docId={cite.doc_id} page={cite.page} q={cite.raw} ctx={cite.snippet} live={live} />
            {!live && <div className="text-xs text-muted">Page images appear when the API runs with the local data package.</div>}
          </>
        ) : <div className="text-sm text-coral">Not found in any source. See exceptions.</div>}
        {field.comment && <div className="rounded-md bg-gray-50 p-2 text-xs"><b>{field.reviewer}:</b> {field.comment}</div>}
      </div>

      <div className="space-y-2 border-t border-line bg-gray-50/60 p-4">
        {editing && (
          <input value={val} onChange={(e) => setVal(e.target.value)} className="num w-full rounded-lg border border-line px-3 py-2 text-sm" placeholder="corrected value" />
        )}
        <input value={comment} onChange={(e) => setComment(e.target.value)} className="w-full rounded-lg border border-line px-3 py-2 text-sm"
          placeholder={editing ? "reason for the change (required)" : "comment (optional)"} />
        {err && <div className="text-xs text-coral">{err}</div>}
        <div className="flex flex-wrap gap-2">
          <Btn tone="teal" small disabled={busy} onClick={() => act("ACCEPT")}><Check size={14} />Accept</Btn>
          {editing
            ? <Btn tone="saffron" small disabled={busy || !comment} onClick={() => act("EDIT")}><Pencil size={14} />Save edit</Btn>
            : <Btn tone="ghost" small onClick={() => setEditing(true)}><Pencil size={14} />Edit</Btn>}
          <Btn tone="coral" small disabled={busy} onClick={() => act("REJECT")}><X size={14} />Reject</Btn>
          <span className="ml-auto self-center text-[11px] text-muted">as <b>{reviewer}</b> · every action is audited</span>
        </div>
      </div>
    </div>
  );
}
