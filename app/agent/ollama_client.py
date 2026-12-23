import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http" + "://" + "localhost:11434",
).rstrip("/")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")

REQUEST_TIMEOUT = 120


class OllamaClientError(RuntimeError):
    """Raised when communication with Ollama fails."""


class OllamaClient:
    """Minimal synchronous client for Ollama's native chat API."""

    def __init__(
        self,
        model: str = OLLAMA_MODEL,
        base_url: str = OLLAMA_BASE_URL,
        timeout: int = REQUEST_TIMEOUT,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }

        if tools is not None:
            payload["tools"] = tools

        body = json.dumps(payload).encode("utf-8")

        request = Request(
            f"{self.base_url}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))

        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaClientError(
                f"Ollama returned HTTP {exc.code}: {detail}"
            ) from exc

        except (URLError, TimeoutError, OSError) as exc:
            raise OllamaClientError(
                f"Could not connect to Ollama at {self.base_url}: {exc}"
            ) from exc

        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise OllamaClientError(
                "Ollama returned an invalid JSON response."
            ) from exc

        if not isinstance(result, dict) or not isinstance(
            result.get("message"), dict
        ):
            raise OllamaClientError(
                "Ollama response is missing a valid assistant message."
            )

        return result
