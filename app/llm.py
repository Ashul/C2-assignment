"""Minimal Ollama client (chat + embeddings) over httpx."""
import json

import httpx

from app.config import get_settings


class LLMUnavailable(RuntimeError):
    """Ollama is unreachable or returned an error."""


def _post(path: str, payload: dict, timeout: float | None = None) -> dict:
    s = get_settings()
    try:
        r = httpx.post(f"{s.ollama_base_url}{path}", json=payload, timeout=timeout or s.llm_timeout_s)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise LLMUnavailable(str(e)) from e


def embed(texts: list[str], batch: int = 32) -> list[list[float]]:
    """Embed texts with the configured Ollama embedding model."""
    s = get_settings()
    out: list[list[float]] = []
    for i in range(0, len(texts), batch):
        part = texts[i:i + batch]
        try:
            data = _post("/api/embed", {"model": s.ollama_embed_model, "input": part})
            out.extend(data["embeddings"])
        except (LLMUnavailable, KeyError):
            for t in part:  # older Ollama: single-prompt endpoint
                data = _post("/api/embeddings", {"model": s.ollama_embed_model, "prompt": t})
                out.append(data["embedding"])
    return out


def embed_query(q: str) -> list[float]:
    return embed(["search_query: " + q])[0]


def embed_documents(texts: list[str]) -> list[list[float]]:
    return embed(["search_document: " + t for t in texts])


def chat(messages: list[dict], json_mode: bool = False, temperature: float = 0.0) -> str:
    s = get_settings()
    payload = {
        "model": s.ollama_chat_model, "messages": messages, "stream": False,
        "options": {"temperature": temperature},
    }
    if json_mode:
        payload["format"] = "json"
    data = _post("/api/chat", payload)
    try:
        return data["message"]["content"]
    except KeyError as e:
        raise LLMUnavailable("malformed chat response") from e


def chat_json(messages: list[dict], retries: int = 1) -> dict | None:
    """Chat expecting a JSON object. Returns None if no valid object after retries."""
    for _ in range(retries + 1):
        raw = chat(messages, json_mode=True)
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return None
