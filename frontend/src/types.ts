export type Status = "PASS" | "FAIL" | "CONDITIONAL" | "MANUAL_REVIEW";
export type Review = "PENDING" | "ACCEPTED" | "EDITED" | "REJECTED";

export interface Citation { doc_id: string; page: number; snippet: string; raw?: string; bbox?: number[] | null }
export interface Field {
  field_id: string; label: string; section: string; period: string | null; value: string | null; unit: string;
  confidence: number; citations: Citation[]; conflict: boolean; critical?: boolean; review: Review;
  reviewer?: string; comment?: string;
}
export interface Metric { metric_id: string; label: string; value: string | null; unit: string; formula: string; inputs: string[]; period: string | null; exception: string | null }
export interface Evidence { status: "LOCATED" | "AMBIGUOUS" | "NOT_FOUND"; doc_id: string | null; page: number | null; lines: number[] | null; bbox: number[] | null; ocr_conf: number | null }
export interface Test {
  test_id: string; rule: string; policy_ref: string; threshold: string; actual: string; status: Status; explanation: string;
  inputs: string[]; review: Review; reviewer?: string; comment?: string; evidence?: Evidence | null;
  basis?: string | null; basis_type?: string | null;
  limit_inputs?: { sources?: Record<string, string>; weak_source?: boolean; pct?: string; base?: string } | null;
}
export interface Exc { exception_id: string; severity: "HIGH" | "MEDIUM" | "LOW"; kind: string; message: string; related: string[]; resolved: boolean }
export interface Doc { doc_id: string; name: string; doc_type: string; source_rank: number; classification: string; pages: number; ocr: boolean; scanned_pages?: number[]; sha256?: string; note?: string }
export interface NoteSection { section_id: string; title: string; order: number; body: string; sources: string[]; review: Review }
export interface Audit { event_id: string; ts: string; actor: string; action: string; target: string; before?: string | null; after?: string | null; note?: string | null }
export interface ReconItem { source: string; item: string; key: string; ours: string | null; theirs: string | null; verdict: string; explanation: string }
export interface Recon { files: string[]; items: ReconItem[]; defects: { file: string; kind: string; severity: string; detail: string }[]; summary: Record<string, number>; error?: string }
export interface Summary { mode: string; model: string | null; note: string; sections: { id: string; title: string; sentences: { text: string; page: number }[] }[]; rejected: unknown[] }
export interface Case {
  case_id: string; issuer: string; issue_type: string; stage: string; overall_status: Status; open_exceptions: number; updated_at: string;
  proposal?: { application_cr: string | null; oversubscription: string | null };
  documents: Doc[]; fields: Field[]; metrics: Metric[]; compliance: Test[]; exceptions: Exc[]; ic_note: NoteSection[]; audit: Audit[];
  review_clock?: { started_at: string; ended_at: string; minutes: number; actions: number; exported: boolean } | null;
  reconciliation?: Recon | null; executive_summary?: Summary | null;
}
export interface Evaluation {
  extraction: Record<string, unknown>; numerical: Record<string, unknown>; traceability: Record<string, unknown>;
  policy: { checks: number; concluded: number; blocked_for_review: number; by_status: Record<string, number> };
  completeness: { note_sections: string; rate: number; executive_summary_mode: string };
  productivity: { timings_s: Record<string, number>; end_to_end_s: number; baseline_hours: [number, number]; target_reduction_pct: number; max_assisted_minutes: [number, number]; assisted_status: string; baseline_status: string };
  usability: { passed: number; total: number; checks: { name: string; passed: boolean }[] } | null;
  robustness: { passed: number; total: number; scenarios: { id: string; passed: boolean }[] } | null;
  ocr: { char_similarity: string; numbers: string } | null;
  exceptions_raised: number; reference_defects_found: number;
}
export interface LabResult { passed: number; total: number; results: { id: string; title: string; category: string; expected: string; passed: boolean; error: string | null; seconds: number }[] }
