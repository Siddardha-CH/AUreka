"""Executive summary drafted from PUBLIC RHP pages, with a number guard.

Policy: AI reads, Python verifies, a human decides.
  * Only PUBLIC documents are sent to a model; RESTRICTED/CONFIDENTIAL text never is.
  * Every sentence must cite one of the pages it was given.
  * Any sentence containing a number that does not appear on its cited page is rejected.
  * No credentials / no network -> an extractive summary (verbatim RHP sentences), no AI at all.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from ..pipeline.extract import norm

MODEL = "claude-opus-5-5"
CACHE = Path(__file__).resolve().parents[3] / "data" / "ai_cache"
MAX_CHARS_PER_SECTION = 14000

SECTIONS = [  # (id, title, heading regex (case-sensitive, as printed), pages to take)
    ("business", "Business overview", r"^\d{1,3}\s+Overview\s+We are", 2),
    ("strengths", "Competitive strengths", r"OUR STRENGTHS", 3),
    ("strategies", "Key business strategies", r"OUR STRATEGIES", 2),
    ("promoters", "Promoters", r"OUR PROMOTERS AND PROMOTER GROUP\s+The Promoters", 2),
]
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")

# An IC note needs promoters' names and roles, not where they live or when they were born.
PERSONAL = [
    re.compile(r"\b(?:His|Her|Their)\s+(?:(?:permanent|current|present|residential)\s+)*(?:residence|address)\b.*?(?<!No)\.(?=\s+[A-Z]|\s*$)", re.S),
    re.compile(r",?\s*born on [A-Z][a-z]+ \d{1,2}, \d{4},?"),
    re.compile(r",?\s*aged (?:about )?\d{1,3} years,?"),
    re.compile(r"\b(?:PAN|DIN|passport|Aadhaar|driving licen[cs]e)\b(?:\s+(?:card|number|no\.?))*\s*(?:is|:)\s*[\w-]+", re.I),
]


def mask_personal(text: str) -> str:
    """Remove residential addresses, birth details and personal ID numbers (data minimisation)."""
    for rx in PERSONAL:
        text = rx.sub(" ", text)
    return re.sub(r"\s{2,}", " ", text)


def locate_sections(rhp) -> list[dict]:
    out = []
    for sid, title, rx, span in SECTIONS:
        pat = re.compile(rx)
        hit = next((p for p in rhp.pages if p.number > 40 and pat.search(norm(p.text))), None)
        if not hit:
            out.append({"id": sid, "title": title, "pages": [], "text": {}})
            continue
        pages = [p for p in rhp.pages[hit.number - 1: hit.number - 1 + span]]
        text = {}
        for p in pages:
            t = re.sub(r"^\d{1,3}\s+", "", norm(p.text))           # printed page number at the top
            if p.number == hit.number:                              # start at the heading, not the page top
                m = re.search(rx.lstrip("^").replace(r"\d{1,3}\s+", ""), t)
                t = t[m.start():] if m else t
            text[p.number] = mask_personal(t)   # before extraction AND before any model sees it
        out.append({"id": sid, "title": title, "pages": [p.number for p in pages], "text": text})
    return out


def _numbers(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(s) if len(n.replace(",", "")) >= 1}


def guard(sentence: str, page: int, pages_text: dict[int, str]) -> tuple[bool, str]:
    """True if the page was provided and every number in the sentence appears on that page."""
    if page not in pages_text:
        return False, f"cites p.{page}, which was not provided"
    have = _numbers(pages_text[page])
    missing = [n for n in _numbers(sentence) if n not in have]
    if missing:
        return False, f"numbers not on p.{page}: {', '.join(sorted(missing))}"
    return True, ""


def extractive(sections: list[dict], per_section: int = 4) -> list[dict]:
    result = []
    for s in sections:
        sents = []
        for pno in s["pages"]:
            text = s["text"][pno]
            for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z“\"])", text):
                sent = re.sub(r"^(?:Overview|OUR [A-Z ]+?)\s+(?=[A-Z][a-z])", "", sent.strip())
                refers_to_layout = re.search(r"\b(image|chart|table|graph|diagram|figure)s? (below|above)|following (table|chart|image)|set out below", sent, re.I)
                if 80 <= len(sent) <= 420 and "see “" not in sent and "on page" not in sent and not sent.isupper() and not refers_to_layout:
                    sents.append({"text": sent, "page": pno})
                if len(sents) >= per_section:
                    break
            if len(sents) >= per_section:
                break
        result.append({"id": s["id"], "title": s["title"], "sentences": sents})
    return result


SCHEMA = {
    "type": "object",
    "properties": {"sections": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "sentences": {"type": "array", "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "page": {"type": "integer"}},
                "required": ["text", "page"], "additionalProperties": False}},
        },
        "required": ["id", "sentences"], "additionalProperties": False}}},
    "required": ["sections"], "additionalProperties": False,
}

SYSTEM = """You draft the executive-summary sections of a bank's Investment Committee note on an IPO.
Use ONLY the RHP page excerpts provided. Each excerpt is tagged with its PDF page number.
Rules:
- Write 3-5 plain, factual sentences per section, in the third person, no marketing adjectives.
- Every sentence must carry the page number it is drawn from in the "page" field, and that page must be one of the tagged pages.
- Copy any number exactly as it appears on that page (same digits). If unsure about a number, leave it out.
- Do not give an investment view or recommendation. Do not use outside knowledge."""


def _prompt(sections: list[dict]) -> str:
    parts = []
    for s in sections:
        if not s["pages"]:
            continue
        body = "\n".join(f"[PAGE {p}]\n{t}" for p, t in s["text"].items())[:MAX_CHARS_PER_SECTION]
        parts.append(f'<section id="{s["id"]}" title="{s["title"]}">\n{body}\n</section>')
    return "Draft these sections:\n\n" + "\n\n".join(parts)


def claude_draft(sections: list[dict], client=None) -> list[dict]:
    """Call Claude with structured output. Raises on any failure; the caller falls back."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",                       # re-run on a fallback model if this one declines
        system=SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": _prompt(sections)}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model declined")
    text = next(b.text for b in resp.content if b.type == "text")
    data = json.loads(text)
    titles = {s["id"]: s["title"] for s in sections}
    return [{"id": s["id"], "title": titles.get(s["id"], s["id"]), "sentences": s["sentences"]} for s in data["sections"]]


def _has_credentials() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()   # `ant auth login` profile


def build_summary(docs: dict, use_ai: bool | None = None, client=None) -> dict:
    rhp = next((d for d in docs.values() if d.doc_type == "RHP" and d.classification == "PUBLIC"), None)
    if rhp is None:
        return {"mode": "none", "model": None, "sections": [], "rejected": [], "note": "No public RHP ingested."}
    sections = locate_sections(rhp)
    pages_text = {p: t for s in sections for p, t in s["text"].items()}
    use_ai = _has_credentials() if use_ai is None else use_ai
    mode, model, note, drafted = "extractive", None, "Verbatim RHP sentences (no AI); home addresses and birth details omitted.", None

    if use_ai:
        key = hashlib.sha256((rhp.sha256 + MODEL + SYSTEM + "masked-v1").encode()).hexdigest()[:16]
        cache = CACHE / f"summary_{key}.json"
        try:
            if client is None and cache.exists():
                drafted = json.loads(cache.read_text(encoding="utf-8"))
            else:
                drafted = claude_draft(sections, client)
                if client is None:
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    cache.write_text(json.dumps(drafted, ensure_ascii=False), encoding="utf-8")
            mode, model, note = "ai", MODEL, "AI draft from public RHP pages; every number verified against its cited page."
        except Exception as e:  # no network, no credit, refusal, bad JSON -> extractive, and say why
            note = f"AI unavailable ({type(e).__name__}); used verbatim RHP sentences instead."
            drafted = None

    if drafted is None:
        drafted = extractive(sections)

    kept, rejected = [], []
    for s in drafted:
        ok_sents = []
        for sent in s["sentences"]:
            ok, why = guard(sent["text"], sent["page"], pages_text)
            (ok_sents if ok else rejected).append(sent if ok else {**sent, "section": s["id"], "reason": why})
        kept.append({**s, "sentences": ok_sents})
    return {"mode": mode, "model": model, "note": note, "doc_id": rhp.doc_id,
            "sections": kept, "rejected": rejected,
            "source_pages": {s["id"]: s["pages"] for s in sections}}
