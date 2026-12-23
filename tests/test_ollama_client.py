import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

import pytest

from app.agent.ollama_client import (
    OllamaClient,
    OllamaClientError,
)


def test_sends_correct_chat_request():
    response_data = {
        "message": {
            "role": "assistant",
            "content": "Investigation complete.",
        }
    }

    client = OllamaClient(model="qwen3:8b")

    with patch(
        "app.agent.ollama_client.urlopen"
    ) as mock_urlopen:
        mock_response = BytesIO(json.dumps(response_data).encode())
        mock_urlopen.return_value.__enter__.return_value = mock_response

        result = client.chat(
            [{"role": "user", "content": "Inspect the database."}],
        )

    assert result == response_data

    request = mock_urlopen.call_args.args[0]
    payload = json.loads(request.data)

    assert request.full_url == "http://localhost:11434/api/chat"
    assert payload["model"] == "qwen3:8b"
    assert payload["stream"] is False


def test_includes_tool_schemas_in_request():
    tools = [
        {
            "type": "function",
            "function": {"name": "get_database_health"},
        }
    ]

    client = OllamaClient()

    with patch(
        "app.agent.ollama_client.urlopen"
    ) as mock_urlopen:
        mock_response = BytesIO(b'{"message":{"role":"assistant","content":"OK"}}')
        mock_urlopen.return_value.__enter__.return_value = mock_response

        client.chat(
            [{"role": "user", "content": "Check database health."}],
            tools=tools,
        )

    payload = json.loads(mock_urlopen.call_args.args[0].data)
    assert payload["tools"] == tools


def test_handles_connection_failure():
    client = OllamaClient()

    with patch(
        "app.agent.ollama_client.urlopen",
        side_effect=URLError("Connection refused"),
    ):
        with pytest.raises(OllamaClientError, match="Could not connect"):
            client.chat([{"role": "user", "content": "Hello"}])


def test_rejects_invalid_json_response():
    client = OllamaClient()

    with patch(
        "app.agent.ollama_client.urlopen"
    ) as mock_urlopen:
        mock_response = BytesIO(b"not-json")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        with pytest.raises(OllamaClientError, match="invalid JSON"):
            client.chat([{"role": "user", "content": "Hello"}])


def test_rejects_response_without_message():
    client = OllamaClient()

    with patch(
        "app.agent.ollama_client.urlopen"
    ) as mock_urlopen:
        mock_response = BytesIO(b'{"done":true}')
        mock_urlopen.return_value.__enter__.return_value = mock_response

        with pytest.raises(OllamaClientError, match="missing"):
            client.chat([{"role": "user", "content": "Hello"}])


def test_uses_custom_configuration():
    client = OllamaClient(
        model="qwen3:8b-opencode",
        base_url="http://127.0.0.1:11434/",
        timeout=30,
    )

    assert client.model == "qwen3:8b-opencode"
    assert client.base_url == "http://127.0.0.1:11434"
    assert client.timeout == 30
