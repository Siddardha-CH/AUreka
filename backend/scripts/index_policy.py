"""OCR the scanned Investment Policy extract locally and index its clauses.

Usage (from backend/):  python -m scripts.index_policy
Prints METADATA ONLY (clause numbers, pages, scores, flags). Policy text stays in data/.
"""
from pathlib import Path

from app.pipeline.ingest import ingest_folder
from app.pipeline.ocr import ocr_document
from app.policy.clauses import build_index
from app.policy.engine import load_rules

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "policy_index.json"

if __name__ == "__main__":
    docs = ingest_folder(ROOT / "data" / "uc2")
    policy = [d for d in docs.values() if d.doc_type == "POLICY"]
    assert len(policy) == 1, f"expected one policy document, found {len(policy)}"
    doc = policy[0]
    lines = ocr_document(doc, only_scanned=False)
    pages = {p: [(l.text, l.conf) for l in ls] for p, ls in lines.items()}
    idx = build_index(doc.meta(), pages, load_rules()["rules"], OUT)
    for m in idx["matches"].values():          # union box of the matched lines, for highlighting
        if m["page"]:
            boxes = [l.bbox for l in lines[m["page"]][m["lines"][0] - 1: m["lines"][1]]]
            m["bbox"] = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
    import json
    OUT.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{doc.name}: {doc.page_count} pages, OCR mean conf {idx['ocr_mean_conf']}, "
          f"low-confidence lines {idx['low_conf_lines']}, clauses found {len(idx['clauses'])}")
    for rid, m in idx["matches"].items():
        where = (f"p.{m['page']} lines {m['lines'][0]}-{m['lines'][1]}" + (f" (under {m['clause']})" if m["clause"] else "")
                 ) if m["page"] else "NOT LOCATED"
        print(f"  {rid:16} {where:18} score {m['score']}  threshold_in_clause={m['threshold_found']}  "
              f"conf={m['conf']}  also_on={m['candidates']}")
    print(f"index written to {OUT.relative_to(ROOT)} (git-ignored)")
