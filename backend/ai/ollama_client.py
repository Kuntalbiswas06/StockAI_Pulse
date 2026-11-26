"""Async Ollama client: model config comes from runtime settings, never hard-coded."""
import json
import logging
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)


class OllamaUnavailable(Exception):
    """Ollama is down / model missing. Callers must NOT drop the announcement."""


class OllamaBadResponse(Exception):
    """Model answered but not with usable JSON."""


@dataclass
class OllamaConfig:
    base_url: str
    model: str
    temperature: float = 0.1
    num_ctx: int = 4096
    timeout: float = 180.0
    num_gpu: int = -1
    max_retries: int = 2


class OllamaClient:
    def __init__(self, cfg: OllamaConfig, http: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self.http = http or httpx.AsyncClient(timeout=cfg.timeout)

    async def aclose(self) -> None:
        await self.http.aclose()

    async def status(self) -> dict:
        try:
            r = await self.http.get(f"{self.cfg.base_url}/api/tags", timeout=4)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            return {"up": False, "error": f"{type(exc).__name__}: {exc}"[:200], "model": self.cfg.model, "model_installed": False}
        names = [m["name"] for m in r.json().get("models", [])]
        installed = any(n == self.cfg.model or n.split(":")[0] == self.cfg.model for n in names)
        return {"up": True, "models": names, "model": self.cfg.model, "model_installed": installed}

    async def generate_json(self, system: str, user: str) -> dict:
        """One chat call requesting JSON. Raises OllamaUnavailable or OllamaBadResponse."""
        options = {"temperature": self.cfg.temperature, "num_ctx": self.cfg.num_ctx}
        if self.cfg.num_gpu >= 0:
            options["num_gpu"] = self.cfg.num_gpu
        body = {
            "model": self.cfg.model, "stream": False, "format": "json", "think": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": options,
        }
        try:
            r = await self.http.post(f"{self.cfg.base_url}/api/chat", json=body, timeout=self.cfg.timeout)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaUnavailable(f"cannot reach Ollama: {exc}") from exc
        except httpx.ReadTimeout as exc:
            raise OllamaUnavailable(f"Ollama timed out after {self.cfg.timeout}s") from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"{type(exc).__name__}: {exc}") from exc
        if r.status_code == 404:
            raise OllamaUnavailable(f"model '{self.cfg.model}' not installed (run: docker compose run --rm ollama-init)")
        if r.status_code >= 500:
            raise OllamaUnavailable(f"Ollama HTTP {r.status_code}")
        r.raise_for_status()
        content = (r.json().get("message") or {}).get("content", "")
        return parse_json_loose(content)


def parse_json_loose(text: str) -> dict:
    """Extract a JSON object even if the model wrapped it in fences or <think> blocks."""
    t = text.strip()
    if "</think>" in t:
        t = t.split("</think>", 1)[1].strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        raise OllamaBadResponse("no JSON object in model output")
    try:
        obj = json.loads(t[start:end + 1])
    except json.JSONDecodeError as exc:
        raise OllamaBadResponse(f"invalid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise OllamaBadResponse("JSON root is not an object")
    return obj
