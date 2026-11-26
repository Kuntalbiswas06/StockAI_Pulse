"""PDF download + text extraction (PyMuPDF, OCR fallback) + chunking.

Security: only http(s) URLs; size-capped streaming; %PDF magic check; filenames are hashes (no path
traversal); identical URLs are never downloaded twice.
"""
import hashlib
import logging
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)
MIN_CHARS_PER_PAGE = 40
OCR_MAX_PAGES = 8


class DocumentError(Exception):
    pass


@dataclass
class ExtractedDocument:
    url: str
    path: str | None = None
    ok: bool = False
    method: str = "none"          # "text" | "ocr" | "none"
    pages: int = 0
    text: str = ""
    metadata: dict = field(default_factory=dict)
    error: str | None = None
    cached: bool = False

    def meta_for_db(self) -> dict:
        d = {k: getattr(self, k) for k in ("url", "path", "ok", "method", "pages", "metadata", "error", "cached")}
        d["chars"] = len(self.text)
        return d


def _safe_path(directory: str, url: str) -> str:
    return os.path.join(directory, hashlib.sha256(url.encode()).hexdigest() + ".pdf")


async def download_pdf(http: httpx.AsyncClient, url: str, directory: str, max_mb: int = 25) -> tuple[str, bool]:
    """Returns (path, was_cached)."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise DocumentError("only http(s) document URLs are allowed")
    os.makedirs(directory, exist_ok=True)
    path = _safe_path(directory, url)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path, True
    limit = max_mb * 1024 * 1024
    tmp = path + ".part"
    try:
        async with http.stream("GET", url, follow_redirects=True) as r:
            if r.status_code >= 400:
                raise DocumentError(f"HTTP {r.status_code} downloading document")
            size = 0
            with open(tmp, "wb") as fh:
                async for chunk in r.aiter_bytes(65536):
                    size += len(chunk)
                    if size > limit:
                        raise DocumentError(f"document larger than {max_mb} MB")
                    fh.write(chunk)
    except httpx.HTTPError as exc:
        _rm(tmp)
        raise DocumentError(f"download failed: {type(exc).__name__}: {exc}") from exc
    except DocumentError:
        _rm(tmp)
        raise
    with open(tmp, "rb") as fh:
        if fh.read(5) != b"%PDF-":
            _rm(tmp)
            raise DocumentError("downloaded file is not a PDF")
    os.replace(tmp, path)
    return path, False


def _rm(p: str) -> None:
    try:
        os.remove(p)
    except OSError:
        pass


def extract_pdf(path: str) -> ExtractedDocument:
    """Text extraction with OCR fallback for scanned PDFs. Never raises on malformed files."""
    import pymupdf as fitz  # PyMuPDF

    doc = ExtractedDocument(url="", path=path)
    try:
        pdf = fitz.open(path)
    except Exception as exc:
        doc.error = f"malformed PDF: {type(exc).__name__}: {exc}"[:300]
        return doc
    try:
        if pdf.needs_pass:
            doc.error = "PDF is password protected"
            return doc
        doc.pages = pdf.page_count
        doc.metadata = {k: v for k, v in (pdf.metadata or {}).items() if v}
        parts = [pdf[i].get_text("text") for i in range(pdf.page_count)]
        text = "\n".join(parts).strip()
        if len(text) >= MIN_CHARS_PER_PAGE * max(1, doc.pages):
            doc.ok, doc.method, doc.text = True, "text", text
            return doc
        # looks scanned -> OCR fallback
        ocr_text = _ocr(pdf)
        if ocr_text:
            doc.ok, doc.method, doc.text = True, "ocr", ocr_text
        elif text:
            doc.ok, doc.method, doc.text = True, "text", text
            doc.error = "little text; OCR unavailable or empty"
        else:
            doc.error = "no extractable text and OCR produced nothing"
        return doc
    except Exception as exc:
        doc.error = f"extraction error: {type(exc).__name__}: {exc}"[:300]
        return doc
    finally:
        pdf.close()


def _ocr(pdf) -> str:
    try:
        import io

        import pytesseract
        from PIL import Image
    except ImportError:
        return ""
    out = []
    try:
        for i in range(min(pdf.page_count, OCR_MAX_PAGES)):
            pix = pdf[i].get_pixmap(dpi=200)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            out.append(pytesseract.image_to_string(img))
    except Exception as exc:  # tesseract binary missing etc.
        log.warning("OCR failed: %s", exc)
        return ""
    return "\n".join(out).strip()


async def fetch_and_extract(http: httpx.AsyncClient, url: str, directory: str, max_mb: int = 25) -> ExtractedDocument:
    try:
        path, cached = await download_pdf(http, url, directory, max_mb)
    except DocumentError as exc:
        return ExtractedDocument(url=url, error=str(exc))
    import asyncio
    doc = await asyncio.to_thread(extract_pdf, path)
    doc.url, doc.cached = url, cached
    return doc


def chunk_text(text: str, size: int, overlap: int = 300, max_chunks: int = 6) -> list[str]:
    """Split on paragraph boundaries where possible. Capped so small local models are never flooded."""
    text = " ".join(text.split()) if "\n" not in text else "\n".join(l.strip() for l in text.splitlines() if l.strip())
    if len(text) <= size:
        return [text]
    chunks, i = [], 0
    while i < len(text) and len(chunks) < max_chunks:
        end = min(len(text), i + size)
        if end < len(text):
            cut = max(text.rfind("\n", i, end), text.rfind(". ", i, end))
            if cut > i + size // 2:
                end = cut + 1
        chunks.append(text[i:end])
        if end >= len(text):
            break
        i = max(end - overlap, i + 1)
    return chunks
