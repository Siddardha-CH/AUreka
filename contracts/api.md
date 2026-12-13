# OfferLedger API contract (v0.1)

Base URL: `http://localhost:8000/api`. All responses are JSON. Money values are **strings**
(exact decimals, e.g. `"2450.75"`) so no precision is lost in JavaScript.
Units are given in a `unit` field (`INR_CR`, `PCT`, `INR`, `COUNT`, `TEXT`, `DATE`).

Mock responses for every endpoint live in `contracts/mock/`. The backend serves them until
the real pipeline is wired in, so the URLs and shapes below are stable.

## Endpoints

| Method | Path | Returns | Mock file |
|---|---|---|---|
| GET | `/cases` | `CaseSummary[]` | `cases.json` |
| GET | `/cases/{case_id}` | `Case` | `case_tonbo.json` |
| GET | `/cases/{case_id}/documents` | `Document[]` | `case_tonbo.json` → `documents` |
| GET | `/cases/{case_id}/fields` | `ExtractedField[]` | `case_tonbo.json` → `fields` |
| GET | `/cases/{case_id}/metrics` | `CalculatedMetric[]` | `case_tonbo.json` → `metrics` |
| GET | `/cases/{case_id}/compliance` | `ComplianceTest[]` | `case_tonbo.json` → `compliance` |
| GET | `/cases/{case_id}/exceptions` | `Exception[]` | `case_tonbo.json` → `exceptions` |
| GET | `/cases/{case_id}/ic-note` | `ICNoteSection[]` | `case_tonbo.json` → `ic_note` |
| GET | `/cases/{case_id}/audit` | `AuditEvent[]` | `case_tonbo.json` → `audit` |
| POST | `/cases/{case_id}/fields/{field_id}/review` | `ExtractedField` | body: `ReviewAction` |
| POST | `/cases/{case_id}/compliance/{test_id}/review` | `ComplianceTest` | body: `ReviewAction` |
| GET | `/cases/{case_id}/export/working.xlsx` | file | (later) |
| GET | `/cases/{case_id}/export/ic-note.docx` | file | (later) |

## Types

```ts
type Status = "PASS" | "FAIL" | "CONDITIONAL" | "MANUAL_REVIEW";
type ReviewState = "PENDING" | "ACCEPTED" | "EDITED" | "REJECTED";
type Classification = "PUBLIC" | "RESTRICTED";

interface CaseSummary {
  case_id: string; issuer: string; issue_type: string;
  stage: string;            // e.g. "Post-anchor"
  overall_status: Status;
  open_exceptions: number;
  updated_at: string;       // ISO 8601
}

interface Case extends CaseSummary {
  documents: Document[]; fields: ExtractedField[]; metrics: CalculatedMetric[];
  compliance: ComplianceTest[]; exceptions: Exception[];
  ic_note: ICNoteSection[]; audit: AuditEvent[];
}

interface Document {
  doc_id: string; name: string;
  doc_type: "RHP" | "EXCHANGE_FILING" | "ANCHOR_FILING" | "POLICY" | "PUBLIC_SNAPSHOT" | "PRIOR_NOTE" | "CME";
  source_rank: number;      // 1 = RHP (highest authority) ... 6 = prior notes
  classification: Classification;
  pages: number; ocr: boolean; version: string;
}

interface Citation {
  doc_id: string; page: number;
  snippet: string;                          // exact text the value came from
  bbox?: [number, number, number, number];  // x0,y0,x1,y1 in PDF points, for highlighting
}

interface ExtractedField {
  field_id: string; label: string; section: string;
  value: string; unit: string;
  confidence: number;                       // 0..1
  citations: Citation[];
  conflict: boolean;                        // true if sources disagree
  review: ReviewState; reviewer?: string; comment?: string;
}

interface CalculatedMetric {
  metric_id: string; label: string;
  value: string; unit: string;
  formula: string;                          // human-readable
  inputs: string[];                         // field_ids / metric_ids used
}

interface ComplianceTest {
  test_id: string; rule: string;
  policy_ref: string;                       // clause + page in the policy extract
  threshold: string; actual: string;
  status: Status; explanation: string;
  inputs: string[];
  review: ReviewState; reviewer?: string; comment?: string;
}

interface Exception {
  exception_id: string; severity: "HIGH" | "MEDIUM" | "LOW";
  kind: "SOURCE_CONFLICT" | "MISSING_FIELD" | "LOW_CONFIDENCE" | "STALE_SOURCE" | "POLICY_BREACH";
  message: string; related: string[]; resolved: boolean;
}

interface ICNoteSection {
  section_id: string; title: string; order: number;
  body: string;                             // markdown; numbers come only from fields/metrics
  sources: string[];                        // field/metric/test ids referenced
  review: ReviewState;
}

interface AuditEvent {
  event_id: string; ts: string; actor: string;  // "system" or reviewer id
  action: string; target: string;
  before?: string; after?: string; note?: string;
}

interface ReviewAction {
  action: "ACCEPT" | "EDIT" | "REJECT";
  reviewer: string; value?: string; comment?: string;
}
```

## Rules both sides rely on

1. Every number shown in the UI must come from a `field` or `metric` and be clickable to its citation.
2. `status` colours: PASS teal, FAIL coral, CONDITIONAL saffron, MANUAL_REVIEW blue (matches the deck).
3. Review actions always create an `AuditEvent`; the UI never edits values silently.
4. Changing a shape here = tell the other person first.
