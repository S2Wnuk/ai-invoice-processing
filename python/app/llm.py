"""Wywołanie lokalnego LLM (Ollama) – te same parametry co node Ollama w n8n."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
SYSTEM_PROMPT = (ROOT / "shared" / "prompts" / "extraction_system.txt").read_text(encoding="utf-8")
SCHEMA = json.loads((ROOT / "shared" / "schema" / "invoice.schema.json").read_text(encoding="utf-8"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("LLM_MODEL", "qwen3:8b")
TIMEOUT_S = 600


@dataclass
class LlmResult:
    content: str                  # surowa odpowiedź modelu (tekst JSON)
    duration_ms: int              # czas podany przez Ollamę
    prompt_tokens: int | None
    completion_tokens: int | None


def extract_invoice(text: str) -> LlmResult:
    body = {
        "model": MODEL,
        "stream": False,
        "think": False,
        "format": SCHEMA,                                  # structured output wg schematu
        "options": {"temperature": 0, "num_ctx": 8192},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    response = httpx.post(f"{OLLAMA_URL}/api/chat", json=body, timeout=TIMEOUT_S)
    response.raise_for_status()                            # błąd HTTP -> wyjątek
    data = response.json()
    return LlmResult(
        content=data["message"]["content"],
        duration_ms=round(data.get("total_duration", 0) / 1e6),
        prompt_tokens=data.get("prompt_eval_count"),
        completion_tokens=data.get("eval_count"),
    )