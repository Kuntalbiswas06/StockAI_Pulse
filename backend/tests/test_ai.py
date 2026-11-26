import copy

import pymupdf as fitz
import httpx
import pytest
import respx
from pydantic import ValidationError

from ai.analyzer import AnalysisFailed, Analyzer
from ai.document_extractor import DocumentError, chunk_text, download_pdf, extract_pdf, fetch_and_extract
from ai.event_classifier import apply_floor, classify_event
from ai.ollama_client import OllamaBadResponse, OllamaUnavailable, parse_json_loose
from ai.schemas import AIAnalysis
from tests.conftest import GOOD_AI, FakeOllama


def _ann(**kw):
    a = {"headline": "KAYNES: Receipt of order", "company": "Kaynes Technology", "ticker": "KAYNES", "exchange": "NSE", "source": "nse",
         "category": "Updates", "body_text": "Kaynes Technology received a purchase order worth Rs 450 crore from a defence customer.", "document_urls": [], "published_at": None}
    a.update(kw)
    return a


def make_pdf(path, text="Hello " * 200):
    d = fitz.open()
    p = d.new_page()
    p.insert_textbox(fitz.Rect(40, 40, 550, 780), text, fontsize=11)
    d.save(path)
    d.close()


# ---- schema ------------------------------------------------------------------
def test_schema_accepts_good_and_normalises_enums():
    a = AIAnalysis.model_validate({**GOOD_AI, "sentiment": "strongly positive", "confidence": "87%"})
    assert a.sentiment == "STRONGLY_POSITIVE" and a.confidence == pytest.approx(0.87)


@pytest.mark.parametrize("bad", [{"sentiment": "BULLISH"}, {"importance": "URGENT"}, {"confidence": 7000}, {"summary": ""}])
def test_schema_rejects_malformed(bad):
    with pytest.raises(ValidationError):
        AIAnalysis.model_validate({**GOOD_AI, **bad})


def test_parse_json_loose_handles_fences_and_think():
    assert parse_json_loose('<think>hmm</think>\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(OllamaBadResponse):
        parse_json_loose("sorry I cannot")


# ---- classifier -----------------------------------------------------------------
@pytest.mark.parametrize("headline,etype,floor", [
    ("Company files for Chapter 11 bankruptcy", "Bankruptcy / Insolvency", "CRITICAL"),
    ("Outcome of Board Meeting - dividend", "Dividend", "MEDIUM"),
    ("Publication of newspaper advertisement", "Routine Disclosure", "LOW"),
    ("Receipt of order from BHEL", "Order / Contract Win", "HIGH"),
])
def test_event_rules(headline, etype, floor):
    assert classify_event(headline, None) == (etype, floor)


def test_floor_only_raises():
    assert apply_floor("LOW", "CRITICAL") == "CRITICAL"
    assert apply_floor("CRITICAL", "LOW") == "CRITICAL"


# ---- analyzer ----------------------------------------------------------------------
async def test_analyze_happy_path(tmp_path):
    client = FakeOllama([GOOD_AI])
    an = Analyzer(client, httpx.AsyncClient(), str(tmp_path))
    out = await an.analyze(_ann())
    assert out.analysis.importance == "HIGH" and out.analysis.source_reliability == "OFFICIAL"
    assert out.five_questions["disclaimer"] and out.meta["origin"] == "feed summary text"


async def test_invalid_json_is_retried_then_succeeds(tmp_path):
    client = FakeOllama([{"nonsense": 1}, GOOD_AI])
    out = await Analyzer(client, httpx.AsyncClient(), str(tmp_path)).analyze(_ann())
    assert out.analysis.event_type == "Order Win" and len(client.calls) == 2
    assert "rejected" in client.calls[1]          # the validation error is fed back to the model


async def test_persistently_invalid_json_fails(tmp_path):
    client = FakeOllama([{"x": 1}] * 5)
    with pytest.raises(AnalysisFailed):
        await Analyzer(client, httpx.AsyncClient(), str(tmp_path), validation_retries=2).analyze(_ann())
    assert len(client.calls) == 3


async def test_ollama_unavailable_propagates(tmp_path):
    with pytest.raises(OllamaUnavailable):
        await Analyzer(FakeOllama([OllamaUnavailable("down")]), httpx.AsyncClient(), str(tmp_path)).analyze(_ann())


async def test_invented_figures_are_dropped(tmp_path):
    bad = copy.deepcopy(GOOD_AI)
    bad["financial_figures"].append({"metric": "Revenue", "value": "Rs 9,999 crore", "period": "FY26", "change": None})
    out = await Analyzer(FakeOllama([bad]), httpx.AsyncClient(), str(tmp_path)).analyze(_ann())
    assert [f.value for f in out.analysis.financial_figures] == ["Rs 450 crore"]
    assert out.analysis.requires_human_review and any("dropped" in n for n in out.meta["guardrail_notes"])


async def test_rule_floor_raises_importance_and_routine_is_neutral(tmp_path):
    low = {**GOOD_AI, "importance": "LOW", "sentiment": "POSITIVE"}
    out = await Analyzer(FakeOllama([low]), httpx.AsyncClient(), str(tmp_path)).analyze(
        _ann(headline="Company files for Chapter 11 bankruptcy", body_text="x" * 100))
    assert out.analysis.importance == "CRITICAL"
    routine = {**GOOD_AI, "importance": "LOW", "sentiment": "POSITIVE"}
    out = await Analyzer(FakeOllama([routine]), httpx.AsyncClient(), str(tmp_path)).analyze(
        _ann(headline="Copy of newspaper publication", body_text="x" * 100))
    assert out.analysis.sentiment == "NEUTRAL"


async def test_low_confidence_strong_sentiment_demoted(tmp_path):
    shaky = {**GOOD_AI, "sentiment": "STRONGLY_NEGATIVE", "confidence": 0.4}
    out = await Analyzer(FakeOllama([shaky]), httpx.AsyncClient(), str(tmp_path)).analyze(_ann())
    assert out.analysis.sentiment == "UNCERTAIN" and out.analysis.requires_human_review


async def test_headline_only_caps_confidence(tmp_path):
    out = await Analyzer(FakeOllama([{**GOOD_AI, "confidence": 0.95}]), httpx.AsyncClient(), str(tmp_path)).analyze(_ann(body_text=None))
    assert out.analysis.confidence <= 0.6 and out.meta["origin"] == "headline only"


async def test_long_text_is_chunked_and_merged(tmp_path):
    client = FakeOllama([])
    long_text = ("Para about results. " * 80 + "\n") * 12
    out = await Analyzer(client, httpx.AsyncClient(), str(tmp_path), max_doc_chars=3000).analyze(_ann(body_text=long_text))
    assert out.meta["chunks"] > 1 and len(client.calls) == out.meta["chunks"] + 1   # N chunk calls + 1 merge


# ---- documents ---------------------------------------------------------------------
def test_chunk_text_bounds():
    chunks = chunk_text("word " * 20000, 4000, max_chunks=4)
    assert 1 < len(chunks) <= 4 and all(len(c) <= 4000 for c in chunks)
    assert chunk_text("short", 4000) == ["short"]


def test_extract_text_pdf(tmp_path):
    p = str(tmp_path / "a.pdf")
    make_pdf(p, "Quarterly results. Net profit Rs 120 crore. " * 20)
    d = extract_pdf(p)
    assert d.ok and d.method == "text" and "Net profit" in d.text and d.pages == 1


def test_malformed_pdf_does_not_raise(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_bytes(b"%PDF-1.4 garbage not a pdf")
    d = extract_pdf(str(p))
    assert not d.ok and d.error


@respx.mock
async def test_download_caches_and_validates(tmp_path):
    pdf = tmp_path / "src.pdf"
    make_pdf(str(pdf))
    route = respx.get("https://x.test/a.pdf").mock(return_value=httpx.Response(200, content=pdf.read_bytes()))
    async with httpx.AsyncClient() as http:
        path, cached = await download_pdf(http, "https://x.test/a.pdf", str(tmp_path / "docs"))
        assert not cached
        path2, cached2 = await download_pdf(http, "https://x.test/a.pdf", str(tmp_path / "docs"))
        assert cached2 and path == path2 and route.call_count == 1      # identical document never re-downloaded
        respx.get("https://x.test/fake.pdf").mock(return_value=httpx.Response(200, content=b"<html>nope</html>"))
        with pytest.raises(DocumentError):
            await download_pdf(http, "https://x.test/fake.pdf", str(tmp_path / "docs"))
        with pytest.raises(DocumentError):
            await download_pdf(http, "file:///etc/passwd", str(tmp_path / "docs"))


@respx.mock
async def test_pdf_text_is_used_by_analyzer(tmp_path):
    pdf = tmp_path / "src.pdf"
    make_pdf(str(pdf), "Board approved dividend of Rs 5 per share. " * 15)
    respx.get("https://x.test/ann.pdf").mock(return_value=httpx.Response(200, content=pdf.read_bytes()))
    client = FakeOllama([{**GOOD_AI, "financial_figures": [{"metric": "Dividend", "value": "Rs 5 per share"}]}])
    async with httpx.AsyncClient() as http:
        out = await Analyzer(client, http, str(tmp_path / "d")).analyze(_ann(document_urls=["https://x.test/ann.pdf"], body_text=None))
    assert out.meta["origin"].startswith("extracted from PDF") and "dividend" in client.calls[0].lower()
    assert out.meta["document"]["ok"] and out.analysis.financial_figures[0].value == "Rs 5 per share"
