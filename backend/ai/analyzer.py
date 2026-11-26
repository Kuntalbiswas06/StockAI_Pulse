"""Orchestrates one analysis: text/PDF -> chunking -> Ollama -> schema validation -> guardrails."""
import logging
import re
import time
from dataclasses import dataclass, field

import httpx
from pydantic import ValidationError

from ai import prompts
from ai.document_extractor import chunk_text, fetch_and_extract
from ai.event_classifier import apply_floor, classify_event
from ai.impact_assessment import assess_impact, five_questions
from ai.ollama_client import OllamaBadResponse, OllamaClient, OllamaUnavailable
from ai.schemas import AIAnalysis
from ai.sentiment import enforce_consistency

log = logging.getLogger(__name__)
OFFICIAL_EXCHANGES = {"NSE", "BSE", "NYSE", "NASDAQ", "SEC"}
_NUM = re.compile(r"\d[\d,]*\.?\d*")


class AnalysisFailed(Exception):
    """Model answered but never produced schema-valid JSON after all retries."""


@dataclass
class AnalysisOutcome:
    analysis: AIAnalysis
    five_questions: dict
    meta: dict = field(default_factory=dict)


def _figure_in_source(value: str, source: str) -> bool:
    nums = [n.replace(",", "").rstrip(".") for n in _NUM.findall(value)]
    if not nums:
        return True  # purely textual figure ("flat YoY"), nothing numeric to verify
    hay = source.replace(",", "")
    return all(n in hay for n in nums)


class Analyzer:
    def __init__(self, client: OllamaClient, http: httpx.AsyncClient, documents_dir: str,
                 max_doc_chars: int = 12000, max_pdf_mb: int = 25, validation_retries: int = 2):
        self.client, self.http = client, http
        self.documents_dir, self.max_doc_chars = documents_dir, max_doc_chars
        self.max_pdf_mb, self.validation_retries = max_pdf_mb, validation_retries

    async def _resolve_text(self, ann: dict) -> tuple[str, str, dict | None, list[str]]:
        notes: list[str] = []
        doc_meta = None
        for url in ann.get("document_urls") or []:
            if not url.lower().split("?")[0].endswith(".pdf") and "attach" not in url.lower() and "pdf" not in url.lower():
                continue
            doc = await fetch_and_extract(self.http, url, self.documents_dir, self.max_pdf_mb)
            doc_meta = doc.meta_for_db()
            if doc.ok and len(doc.text) > 80:
                return doc.text, f"extracted from PDF via {doc.method.upper()}", doc_meta, notes
            notes.append(f"PDF unusable ({doc.error or 'empty'}); fell back to feed text")
            break
        body = (ann.get("body_text") or "").strip()
        if len(body) > 40:
            return body, "feed summary text", doc_meta, notes
        notes.append("only a headline was available")
        return ann["headline"], "headline only", doc_meta, notes

    async def _ask(self, system: str, user: str) -> AIAnalysis:
        last_err = ""
        for attempt in range(self.validation_retries + 1):
            prompt = user if not last_err else user + f"\n\nYour previous answer was rejected: {last_err}\nReturn corrected JSON only."
            try:
                raw = await self.client.generate_json(system, prompt)
                return AIAnalysis.model_validate(raw)
            except (OllamaBadResponse, ValidationError) as exc:
                last_err = str(exc)[:400]
                log.warning("AI output rejected (attempt %d): %s", attempt + 1, last_err)
        raise AnalysisFailed(f"no valid JSON after {self.validation_retries + 1} attempts: {last_err}")

    async def analyze(self, ann: dict) -> AnalysisOutcome:
        t0 = time.perf_counter()
        text, origin, doc_meta, notes = await self._resolve_text(ann)
        etype_rule, floor = classify_event(ann["headline"], ann.get("category"), text)
        chunks = chunk_text(text, self.max_doc_chars)
        pub = ann["published_at"].isoformat() if ann.get("published_at") else None

        def prompt_for(chunk: str, i: int) -> str:
            note = f" - part {i + 1} of {len(chunks)}" if len(chunks) > 1 else ""
            return prompts.build_user_prompt(
                headline=ann["headline"], company=ann.get("company"), ticker=ann.get("ticker"), exchange=ann["exchange"],
                category=ann.get("category"), source=ann["source"], published=pub, text=chunk, text_origin=origin, chunk_note=note)

        partials = [await self._ask(prompts.SYSTEM, prompt_for(c, i)) for i, c in enumerate(chunks)]
        if len(partials) == 1:
            result = partials[0]
        else:
            merged = prompts.build_merge_prompt([p.model_dump_json() for p in partials], ann["headline"])
            result = await self._ask(prompts.SYSTEM, merged)
            notes.append(f"long document analysed in {len(chunks)} chunks and merged")

        notes += self._guardrails(result, ann, text, etype_rule, floor, origin)
        assess_impact(result)
        meta = {"origin": origin, "chunks": len(chunks), "model": self.client.cfg.model, "document": doc_meta,
                "guardrail_notes": notes, "latency_ms": round((time.perf_counter() - t0) * 1000),
                "source_text_chars": len(text), "rule_event_type": etype_rule, "rule_importance_floor": floor}
        return AnalysisOutcome(result, five_questions(result), meta)

    @staticmethod
    def _guardrails(a: AIAnalysis, ann: dict, source_text: str, etype_rule, floor, origin) -> list[str]:
        notes: list[str] = []
        # identity comes from the feed, not the model
        a.company = ann.get("company") or a.company
        a.ticker = ann.get("ticker") or a.ticker
        a.source_reliability = "OFFICIAL" if ann["exchange"] in OFFICIAL_EXCHANGES else "REPUTABLE_MEDIA"
        # never keep a number the source text does not contain
        hay = source_text + " " + ann["headline"]
        kept = [f for f in a.financial_figures if _figure_in_source(f.value, hay)]
        if len(kept) != len(a.financial_figures):
            notes.append(f"dropped {len(a.financial_figures) - len(kept)} figure(s) not found in the source text")
            a.requires_human_review = True
        a.financial_figures = kept
        new_imp = apply_floor(a.importance, floor)
        if new_imp != a.importance:
            notes.append(f"importance raised {a.importance}->{new_imp} by rule ({etype_rule})")
            a.importance = new_imp
        if not a.event_type or a.event_type.lower() in ("unknown", "other", "n/a"):
            a.event_type = etype_rule or "Uncategorised"
        notes += enforce_consistency(a, etype_rule)
        if origin == "headline only":
            a.confidence = min(a.confidence, 0.6)
            a.requires_human_review = True
            notes.append("headline-only input: confidence capped at 0.6")
        return notes
