"""Telegram Bot API sender. The bot token is never logged or placed in exception text."""
import httpx


class TelegramError(Exception):
    def __init__(self, message: str, retry_after: int | None = None, permanent: bool = False):
        super().__init__(message)
        self.retry_after, self.permanent = retry_after, permanent


async def send_telegram(http: httpx.AsyncClient, token: str, chat_id: str, html_text: str, button_url: str | None = None) -> dict:
    if not token or not chat_id:
        raise TelegramError("Telegram bot token / chat id not configured", permanent=True)
    payload: dict = {"chat_id": chat_id, "text": html_text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if button_url and button_url.startswith(("http://", "https://")):
        payload["reply_markup"] = {"inline_keyboard": [[{"text": "VIEW ORIGINAL ANNOUNCEMENT", "url": button_url}]]}
    try:
        r = await http.post(f"https://api.telegram.org/bot{token}/sendMessage", json=payload, timeout=15)
    except httpx.HTTPError as exc:
        raise TelegramError(f"network error contacting Telegram ({type(exc).__name__})") from None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 429:
        raise TelegramError("Telegram rate limit", retry_after=int((data.get("parameters") or {}).get("retry_after", 5)))
    if not data.get("ok"):
        desc = str(data.get("description", f"HTTP {r.status_code}"))
        raise TelegramError(f"Telegram rejected message: {desc}", permanent=r.status_code in (400, 401, 403, 404))
    return {"message_id": data["result"]["message_id"]}
