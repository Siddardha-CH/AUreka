"""Turn OCR'd policy pages into a clause index, then locate the clause behind each rule.

The index (with clause text) is written to data/policy_index.json, which is git-ignored: policy
text never enters the repository. Callers outside this module only need clause number, page,
score and whether the threshold appears in that clause.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

HEADING = re.compile(r"^\s*(?:clause\s+|section\s+)?(\d{1,2}(?:\.\d{1,2}){0,3})[.)]?\s+(?=[A-Za-z(])", re.I)


@dataclass
class Clause:
    number: str
    page: int
    text: str = ""
    conf: float = 1.0
    lines: int = 0


@dataclass
class RuleMatch:
    rule_id: str
    clause: str | None
    page: int | None
    score: int
    threshold_found: bool
    conf: float | None
    candidates: list[str] = field(default_factory=list)   # other pages with near-equal evidence
    lines: list[int] = field(default_factory=list)        # matched OCR line range on that page (1-based)
    related: dict | None = None      # same topic but NOT evidence (threshold absent, or the SME section): a reading hint


def build_clauses(pages: dict[int, list[tuple[str, float]]]) -> list[Clause]:
    """pages: {page_number: [(line_text, confidence), ...]} in reading order."""
    clauses: list[Clause] = []
    cur = Clause(number="preamble", page=min(pages) if pages else 1)
    confs: list[float] = []

    def close():
        nonlocal cur, confs
        if cur.text.strip():
            cur.conf = round(sum(confs) / len(confs), 3) if confs else 1.0
            clauses.append(cur)

    for pno in sorted(pages):
        for text, conf in pages[pno]:
            m = HEADING.match(text)
            if m:
                close()
                cur, confs = Clause(number=m.group(1), page=pno), []
            cur.text += (" " if cur.text else "") + text.strip()
            cur.lines += 1
            confs.append(conf)
    close()
    return clauses


def match_rule(rule: dict, clauses: list[Clause]) -> RuleMatch:
    spec = rule.get("match") or {}
    kws = [re.compile(k, re.I) for k in spec.get("keywords", [])]
    thr = re.compile(spec["threshold"], re.I) if spec.get("threshold") else None
    scored = []
    for c in clauses:
        kw = sum(1 for k in kws if k.search(c.text))
        has_thr = bool(thr and thr.search(c.text))
        scored.append((kw + (2 if has_thr else 0), has_thr, c))
    scored.sort(key=lambda x: (-x[0], x[2].page))
    if not scored or scored[0][0] < 2:
        return RuleMatch(rule["rule_id"], None, None, scored[0][0] if scored else 0, False, None)
    best_score, has_thr, c = scored[0]
    runners = [x[2].number for x in scored[1:4] if x[0] >= max(2, best_score - 1)]
    return RuleMatch(rule["rule_id"], c.number, c.page, best_score, has_thr, c.conf, runners)


WINDOW = 7   # lines; policy extracts are often table-shaped, so match on line windows, not clauses


def _nearest_heading(pages, pno: int, line_idx: int) -> str | None:
    """Closest numbered heading at or above the window (same page first, then earlier pages)."""
    for p in sorted([x for x in pages if x <= pno], reverse=True):
        lines = pages[p]
        start = line_idx if p == pno else len(lines) - 1
        for i in range(min(start, len(lines) - 1), -1, -1):
            m = HEADING.match(lines[i][0])
            if m:
                return m.group(1)
    return None


SME = re.compile(r"\bSME\b", re.I)


def _related(rule: dict, pages, sme_from: dict[int, int]) -> dict | None:
    """First line on the rule's main topic, so a reviewer knows where to look when there is no evidence."""
    kw = (rule.get("match") or {}).get("keywords") or []
    if not kw:
        return None
    topic = re.compile(kw[0], re.I)
    for pno in sorted(pages):
        for i, (t, _) in enumerate(pages[pno]):
            if topic.search(t):
                return {"page": pno, "line": i + 1, "sme_section": i >= sme_from.get(pno, 10 ** 6)}
    return None


def match_rule_windows(rule: dict, pages: dict[int, list[tuple[str, float]]], sme_issue: bool = False) -> RuleMatch:
    spec = rule.get("match") or {}
    kws = [re.compile(k, re.I) for k in spec.get("keywords", [])]
    thr = re.compile(spec["threshold"], re.I) if spec.get("threshold") else None
    exclude = re.compile(spec["exclude"], re.I) if spec.get("exclude") else None
    require = re.compile(spec["require"], re.I) if spec.get("require") else None
    # The extract has separate SME criteria. They are not evidence for a mainboard issue.
    sme_from = {} if sme_issue else {p: next((i for i, (t, _) in enumerate(ls) if SME.search(t)), 10 ** 6)
                                     for p, ls in pages.items()}
    scored, sme_hit = [], None
    for pno in sorted(pages):
        lines = pages[pno]
        for i in range(max(1, len(lines) - WINDOW + 1)):
            win = lines[i:i + WINDOW]
            text = " ".join(t for t, _ in win)
            if (exclude and exclude.search(text)) or (require and not require.search(text)):
                continue
            if i + WINDOW > sme_from.get(pno, 10 ** 6):
                if not sme_hit and thr and thr.search(text) and any(k.search(text) for k in kws):
                    sme_hit = {"page": pno, "line": i + 1, "sme_section": True}
                continue
            kw = sum(1 for k in kws if k.search(text))
            has_thr = bool(thr and thr.search(text))
            # A window only counts as evidence if the threshold itself is in it.
            score = kw + 3 if has_thr else 0
            if score:
                scored.append((score, pno, i, has_thr, sum(c for _, c in win) / len(win)))
    scored.sort(key=lambda x: (-x[0], x[1], x[2]))
    if not scored or scored[0][0] < 4:      # threshold + at least one keyword
        m = RuleMatch(rule["rule_id"], None, None, scored[0][0] if scored else 0, False, None)
        m.related = sme_hit or _related(rule, pages, sme_from)
        return m
    score, pno, i, has_thr, conf = scored[0]
    others = sorted({f"p.{x[1]}" for x in scored[1:] if x[0] >= score - 1 and x[1] != pno})[:3]
    m = RuleMatch(rule["rule_id"], _nearest_heading(pages, pno, i), pno, score, has_thr, round(conf, 3), others)
    m.lines = [i + 1, min(i + WINDOW, len(pages[pno]))]
    return m


def build_index(doc_meta: dict, pages: dict[int, list[tuple[str, float]]], rules: list[dict], out: Path) -> dict:
    clauses = build_clauses(pages)
    matches = [match_rule_windows(r, pages) for r in rules]
    all_conf = [c for lines in pages.values() for _, c in lines]
    index = {
        "document": {k: doc_meta[k] for k in ("doc_id", "name", "sha256", "pages")},
        "ocr_mean_conf": round(sum(all_conf) / len(all_conf), 4) if all_conf else None,
        "low_conf_lines": sum(1 for c in all_conf if c < 0.8),
        "clauses": [asdict(c) for c in clauses],
        "matches": {m.rule_id: asdict(m) for m in matches},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index


def load_index(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
