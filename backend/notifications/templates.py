"""Message templates (Telegram HTML, email HTML + plain-text fallback)."""
from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

EMOJI = {"CRITICAL": "🔴🚨", "HIGH": "🚨", "MEDIUM": "🔔", "LOW": "ℹ️"}
DISCLAIMER = "AI interpretation, not investment advice or a price prediction. Verify the original filing."


def fmt_local(dt: datetime | None, tz: str, seconds: bool = False) -> str:
    if dt is None:
        return "not provided by source"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(tz)).strftime("%d %b %I:%M:%S %p" if seconds else "%d %b %I:%M %p")


def _lines(items: list[str], n: int = 3) -> str:
    return "\n".join(f"• {escape(i)}" for i in items[:n]) if items else "—"


def telegram_alert(ann: dict, a: dict | None, tz: str, watch: bool, reason: str) -> str:
    head = f"{EMOJI.get((a or {}).get('importance', 'MEDIUM'), '🔔')} <b>STOCKPULSE AI</b>"
    if a is None:
        body = (f"{head}\n<b>ALERT – AI ANALYSIS UNAVAILABLE</b>\n\n<b>{escape(ann['headline'])}</b>\n"
                f"Exchange: {escape(ann['exchange'])}   Category: {escape(ann.get('category') or '—')}\n\n"
                "Flagged by rule-based keywords only; no sentiment was computed.")
    else:
        body = (f"{head}\n<b>{escape(a['importance'])} IMPORTANCE ALERT</b>"
                f"{'  ⭐ WATCHLIST' if watch else ''}\n\n"
                f"<b>Company:</b> {escape(ann.get('company') or ann.get('ticker') or '—')}"
                f"{' (' + escape(ann['ticker']) + ')' if ann.get('ticker') else ''}\n"
                f"<b>Exchange:</b> {escape(ann['exchange'])}\n<b>Event:</b> {escape(a['event_type'])}\n\n"
                f"<b>Sentiment:</b> {escape(a['sentiment'].replace('_', ' '))}\n"
                f"<b>AI confidence:</b> {round(a['confidence'] * 100)}%\n\n"
                f"<b>SUMMARY</b>\n{escape(a['summary'])}\n\n"
                f"<b>POTENTIAL OPPORTUNITIES</b>\n{_lines(a.get('potential_opportunities', []), 2)}\n\n"
                f"<b>RISKS</b>\n{_lines(a.get('potential_risks', []), 3)}")
        if a.get("requires_human_review"):
            body += "\n\n⚠️ <i>AI flagged this for human review.</i>"
    body += (f"\n\n<b>Published:</b> {fmt_local(ann.get('published_at'), tz)}\n"
             f"<b>Detected:</b> {fmt_local(ann.get('detected_at'), tz, True)}\n"
             f"<b>Source:</b> {escape(ann['source'])}\n<i>{escape(reason)}</i>\n<i>{DISCLAIMER}</i>")
    return body[:4000]


def email_alert(ann: dict, a: dict | None, tz: str, watch: bool, reason: str) -> tuple[str, str, str]:
    imp = a["importance"] if a else "UNANALYSED"
    subject = f"[StockPulse {imp}] {ann.get('ticker') or ann.get('company') or ''}: {ann['headline']}"[:200]
    pub, det = fmt_local(ann.get("published_at"), tz), fmt_local(ann.get("detected_at"), tz, True)
    url = ann.get("url") or ""
    plain = [f"STOCKPULSE AI – {imp} ALERT{' (WATCHLIST)' if watch else ''}", "",
             f"Company: {ann.get('company') or '-'} ({ann.get('ticker') or '-'})", f"Exchange: {ann['exchange']}",
             f"Headline: {ann['headline']}"]
    if a:
        plain += [f"Event: {a['event_type']}", f"Sentiment: {a['sentiment']}  Confidence: {round(a['confidence'] * 100)}%", "",
                  "SUMMARY", a["summary"], "", "RISKS", *[f"- {r}" for r in a.get("potential_risks", [])[:4]]]
    else:
        plain += ["", "AI analysis was unavailable; flagged by keyword rules only."]
    plain += ["", f"Published: {pub}", f"Detected: {det}", f"Source: {ann['source']}", f"Original: {url}", "", reason, DISCLAIMER]
    colour = {"CRITICAL": "#ff3b6b", "HIGH": "#f5a524", "MEDIUM": "#3b82f6"}.get(imp, "#64748b")
    rows = ""
    if a:
        rows = (f"<p><b>{escape(a['event_type'])}</b> · {escape(a['sentiment'].replace('_', ' '))} · "
                f"confidence {round(a['confidence'] * 100)}%</p><p>{escape(a['summary'])}</p>"
                f"<p><b>Risks</b></p><ul>{''.join(f'<li>{escape(r)}</li>' for r in a.get('potential_risks', [])[:4]) or '<li>—</li>'}</ul>")
    html = (f"<div style='font-family:Arial,sans-serif;max-width:640px;margin:auto;border:1px solid #e2e8f0;border-radius:8px'>"
            f"<div style='background:{colour};color:#fff;padding:12px 16px;font-weight:bold'>STOCKPULSE AI · {imp}"
            f"{' · WATCHLIST' if watch else ''}</div><div style='padding:16px'>"
            f"<h3 style='margin:0 0 8px'>{escape(ann['headline'])}</h3>"
            f"<p style='color:#475569;margin:0 0 12px'>{escape(ann.get('company') or '')} {escape(ann.get('ticker') or '')} · {escape(ann['exchange'])}</p>"
            f"{rows}<p style='color:#475569'>Published: {pub}<br>Detected: {det}<br>Source: {escape(ann['source'])}</p>"
            f"{f'<p><a href=\"{escape(url)}\">View original announcement</a></p>' if url.startswith('http') else ''}"
            f"<p style='font-size:12px;color:#94a3b8'>{escape(reason)}<br>{DISCLAIMER}</p></div></div>")
    return subject, plain_join(plain), html


def plain_join(lines: list[str]) -> str:
    return "\n".join(lines)


def daily_digest(items: list[dict], tz: str, day_label: str) -> tuple[str, str, str, str]:
    """Returns (subject, plain, html, telegram_html)."""
    subject = f"StockPulse daily summary – {day_label} ({len(items)} notable)"
    plain = [subject, ""]
    tg = [f"📊 <b>STOCKPULSE DAILY SUMMARY</b> – {escape(day_label)}", ""]
    li = ""
    for it in items[:25]:
        a, ann = it["analysis"], it["ann"]
        line = f"[{a['importance']}/{a['sentiment']}] {ann.get('ticker') or ann.get('company') or ''}: {a['summary'][:140]}"
        plain.append("- " + line)
        tg.append(f"• <b>{escape(a['importance'])}</b> {escape(ann.get('ticker') or '')} – {escape(a['summary'][:120])}")
        li += f"<li><b>{escape(a['importance'])}</b> {escape(ann.get('ticker') or '')}: {escape(a['summary'][:160])}</li>"
    if not items:
        plain.append("No high-importance announcements in the last 24 hours.")
        tg.append("No high-importance announcements in the last 24 hours.")
    html = f"<div style='font-family:Arial,sans-serif'><h3>{escape(subject)}</h3><ul>{li or '<li>Nothing notable.</li>'}</ul><p style='font-size:12px;color:#94a3b8'>{DISCLAIMER}</p></div>"
    tg.append(f"\n<i>{DISCLAIMER}</i>")
    return subject, "\n".join(plain), html, "\n".join(tg)[:4000]
