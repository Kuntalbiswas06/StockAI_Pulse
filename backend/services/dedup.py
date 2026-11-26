"""Duplicate-detection primitives: canonical URLs, content hashes, similarity."""
import hashlib
import re
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_.*|ref|ocid|cmpid|source)$", re.I)
_PUNCT = re.compile(r"[^a-z0-9 ]+")
_STOP = {"ltd", "limited", "inc", "corp", "corporation", "co", "plc", "the", "of", "and", "pvt", "private"}


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    p = urlsplit(url.strip())
    query = sorted((k, v) for k, v in parse_qsl(p.query) if not _TRACKING.match(k))
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, urlencode(query), ""))


def normalize_text(s: str | None) -> str:
    s = _PUNCT.sub(" ", (s or "").lower())
    return " ".join(w for w in s.split() if w not in _STOP)


def content_hash(company: str | None, ticker: str | None, headline: str) -> str:
    basis = "|".join([normalize_text(company), (ticker or "").upper(), normalize_text(headline)])
    return hashlib.sha256(basis.encode()).hexdigest()


def dedupe_key(source: str, source_id: str) -> str:
    return f"{source}:{source_id}"


def similarity(a: str, b: str) -> float:
    """0..1 similarity of two headlines (token-set Jaccard blended with sequence ratio)."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    return 0.5 * jaccard + 0.5 * SequenceMatcher(None, na, nb).ratio()
