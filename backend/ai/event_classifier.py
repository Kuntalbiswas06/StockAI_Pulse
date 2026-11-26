"""Rule-based event typing + importance FLOORS. The LLM can raise importance but never go below a floor
for events that are unambiguously serious (bankruptcy, fraud, trading halt ...)."""
import re

from ai.schemas import IMPORTANCE_RANK

# (regex, event_type, floor)  - first match wins, ordered most severe first
RULES: list[tuple[re.Pattern, str, str]] = [(re.compile(p, re.I), t, f) for p, t, f in [
    (r"bankruptcy|insolvency|\bnclt\b|chapter 11|chapter 7|liquidation|winding up|item 1\.03", "Bankruptcy / Insolvency", "CRITICAL"),
    (r"fraud|forensic audit|sebi (order|show cause)|\bsec (charges|investigation|subpoena)|enforcement action|raid by|\bed (raid|attach)", "Regulatory / Fraud Action", "CRITICAL"),
    (r"resign(s|ed|ation)? of .*(ceo|cfo|managing director|auditor|chairman)|(ceo|cfo|auditor|md).{0,30}resign|item 4\.0[12]|item 5\.02", "Senior Management / Auditor Change", "HIGH"),
    (r"trading halt|delist|suspension of trading|default on|payment default", "Trading / Default Event", "CRITICAL"),
    (r"acqui(re|sition)|merger|amalgamation|takeover|open offer|demerger", "Merger / Acquisition", "HIGH"),
    (r"buy ?back", "Buyback", "HIGH"),
    (r"financial results|quarterly results|annual results|earnings|10-q|10-k|results for the (quarter|year)", "Financial Results", "HIGH"),
    (r"order|contract|letter of award|\bloa\b|work order|awarded|bagged|wins? ", "Order / Contract Win", "HIGH"),
    (r"fund ?raising|qip|rights issue|preferential|public offer|\bipo\b|s-1|debenture|capital rais|offering", "Capital Raising", "HIGH"),
    (r"insider|form 4|promoter.{0,40}(sale|sell|buy|acquir|pledge)|bulk deal|block deal|13d|13g|stake (sale|purchase)", "Insider / Ownership Transaction", "MEDIUM"),
    (r"credit rating|rating (upgrade|downgrade|reaffirm)|crisil|icra|care ratings", "Credit Rating", "HIGH"),
    (r"dividend", "Dividend", "MEDIUM"),
    (r"stock split|sub-?division|bonus (issue|shares)", "Stock Split / Bonus", "MEDIUM"),
    (r"board meeting|outcome of board", "Board Meeting", "MEDIUM"),
    (r"shareholding pattern", "Shareholding Pattern", "LOW"),
    (r"newspaper (publication|advertisement)|publication of newspaper|trading window|compliance certificate|regulation 74|intimation of (closure|record date)|copy of newspaper|loss of share certificate|duplicate share", "Routine Disclosure", "LOW"),
    (r"def 14a|proxy statement|annual general meeting|\bagm\b|postal ballot", "Shareholder Meeting / Proxy", "LOW"),
]]


def classify_event(headline: str, category: str | None, body: str | None = None) -> tuple[str | None, str | None]:
    """Returns (event_type, importance_floor) or (None, None) if nothing matches."""
    hay = " ".join(x for x in (headline, category, (body or "")[:600]) if x)
    for rx, etype, floor in RULES:
        if rx.search(hay):
            return etype, floor
    return None, None


def apply_floor(importance: str, floor: str | None) -> str:
    if floor and IMPORTANCE_RANK[floor] > IMPORTANCE_RANK[importance]:
        return floor
    return importance
