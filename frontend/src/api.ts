import type { Case, Evaluation, Field, LabResult, Test } from "./types";

const BASE = "/api";

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `${res.status}`;
    try { msg = (await res.json()).detail ?? msg; } catch { /* keep status */ }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => fetch(`${BASE}/health`).then(j<{ ok: boolean; mode: "pipeline" | "mock"; error?: string | null }>),
  case: (id: string) => fetch(`${BASE}/cases/${id}`).then(j<Case>),
  evaluation: () => fetch(`${BASE}/evaluation`).then(j<Evaluation>),
  review: (id: string, kind: "fields" | "compliance", itemId: string, body: { action: string; reviewer: string; value?: string; comment?: string }) =>
    fetch(`${BASE}/cases/${id}/${kind}/${itemId}/review`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(j<Field | Test>),
  proposal: (id: string, body: { application_cr: string; oversubscription: string; reviewer: string }) =>
    fetch(`${BASE}/cases/${id}/proposal`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(j<unknown>),
  resetDemo: () => fetch(`${BASE}/demo/reset`, { method: "POST" }).then(j<{ ok: boolean }>),
  runLab: () => fetch(`${BASE}/lab/run`, { method: "POST" }).then(j<LabResult>),
  pageUrl: (docId: string, page: number, opts: { q?: string; ctx?: string; box?: number[] | null } = {}) => {
    const p = new URLSearchParams();
    if (opts.q) p.set("q", opts.q);
    if (opts.ctx) p.set("ctx", opts.ctx.slice(0, 400));
    if (opts.box) p.set("box", opts.box.join(","));
    return `${BASE}/documents/${docId}/pages/${page}.png?${p}`;
  },
  exportUrl: (id: string, kind: "working.xlsx" | "ic-note.docx" | "ic-pack.zip") => `${BASE}/cases/${id}/export/${kind}`,
};
