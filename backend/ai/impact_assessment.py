"""Derives the market-impact label and guarantees the 5 investor questions are populated."""
from ai.schemas import AIAnalysis

DISCLAIMER = ("AI interpretation of the source text. Not investment advice, not a trading signal and not a price "
              "prediction. Verify against the original filing.")


def assess_impact(a: AIAnalysis) -> None:
    if a.market_impact_assessment != "UNCLEAR":
        return
    if a.importance == "CRITICAL" or (a.importance == "HIGH" and a.sentiment in ("STRONGLY_POSITIVE", "STRONGLY_NEGATIVE")):
        a.market_impact_assessment = "POTENTIALLY_SIGNIFICANT"
    elif a.importance == "HIGH":
        a.market_impact_assessment = "MODERATE"
    elif a.importance in ("MEDIUM", "LOW"):
        a.market_impact_assessment = "MINOR"


def five_questions(a: AIAnalysis) -> dict:
    """What happened / why it matters / metrics affected / risks / what to investigate next."""
    metrics = [f.metric for f in a.financial_figures][:6]
    return {
        "what_happened": a.summary,
        "why_it_matters": a.reasoning or "; ".join(a.potential_opportunities[:2]) or None,
        "metrics_affected": metrics,
        "risks": a.potential_risks,
        "investigate_next": a.investigate_next,
        "disclaimer": DISCLAIMER,
    }
