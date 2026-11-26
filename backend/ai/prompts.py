"""Prompt templates. The model must only use facts present in the supplied text."""

SYSTEM = """You are a financial-disclosure analyst assisting an individual investor.
Rules:
- Use ONLY facts present in the SOURCE below. Never invent numbers, dates, names or events.
- If a figure is not stated, leave it out. Copy figures verbatim with currency and period.
- Judge sentiment from business context, not from keywords (e.g. a large order with weak payment terms is mixed).
- Distinguish fact (key_developments, financial_figures) from interpretation (opportunities, risks, reasoning).
- This is analysis, NOT a trading signal and NOT a price prediction.
- If the text is routine, administrative, or too thin to judge, use NEUTRAL or UNCERTAIN and set requires_human_review accordingly.
- Respond with ONE JSON object only. No markdown, no commentary."""

JSON_SHAPE = """{
 "company": string|null, "ticker": string|null,
 "event_type": short label such as "Quarterly Results", "Order Win", "Insider Transaction (Form 4)", "Board Meeting Outcome",
 "sentiment": "STRONGLY_POSITIVE"|"POSITIVE"|"NEUTRAL"|"NEGATIVE"|"STRONGLY_NEGATIVE"|"UNCERTAIN",
 "importance": "CRITICAL"|"HIGH"|"MEDIUM"|"LOW",
 "confidence": number 0..1,
 "summary": 1-3 plain sentences,
 "reasoning": why you chose this sentiment and importance,
 "key_developments": [string],
 "financial_figures": [{"metric": string, "value": string, "period": string|null, "change": string|null}],
 "potential_opportunities": [string], "potential_risks": [string], "affected_sectors": [string],
 "time_horizon": "IMMEDIATE"|"SHORT_TERM"|"MEDIUM_TERM"|"LONG_TERM"|"UNCLEAR",
 "market_impact_assessment": "POTENTIALLY_SIGNIFICANT"|"MODERATE"|"MINOR"|"UNCLEAR",
 "investigate_next": [what an investor should check next],
 "requires_human_review": boolean
}"""

IMPORTANCE_GUIDE = """Importance guide:
CRITICAL: bankruptcy/insolvency, major fraud or regulatory action, unexpected CEO/CFO/auditor exit, delisting, trading halt.
HIGH: significant contracts or orders, acquisitions/mergers, major results, important capital raising, large insider/promoter transactions, rating changes.
MEDIUM: management updates, notable corporate actions, ordinary results of a small effect.
LOW: routine disclosures, minor administrative updates, newspaper-publication notices, trading-window closures."""


def build_user_prompt(*, headline: str, company: str | None, ticker: str | None, exchange: str,
                      category: str | None, source: str, published: str | None, text: str,
                      text_origin: str, chunk_note: str = "") -> str:
    return f"""{IMPORTANCE_GUIDE}

SOURCE METADATA (trusted, from the feed):
- Source: {source} ({exchange})
- Company: {company or 'unknown'}  Ticker: {ticker or 'unknown'}
- Category: {category or 'unknown'}
- Published (UTC): {published or 'not provided by source'}
- Headline: {headline}

SOURCE TEXT (origin: {text_origin}){chunk_note}:
\"\"\"
{text}
\"\"\"

Return JSON with exactly this shape:
{JSON_SHAPE}"""


def build_merge_prompt(partials: list[str], headline: str) -> str:
    joined = "\n---\n".join(partials)
    return f"""Several partial analyses were made of consecutive parts of ONE document titled: {headline}
Merge them into a single analysis. Keep only facts that appear in the partials; do not add new ones.
Pick the highest justified importance. Deduplicate lists.

PARTIAL ANALYSES:
{joined}

Return JSON with exactly this shape:
{JSON_SHAPE}"""
