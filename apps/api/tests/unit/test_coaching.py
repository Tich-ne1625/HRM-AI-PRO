import json

import httpx
import pytest
from google import genai
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.ai.provider import ProviderError
from app.modules.coaching.provider import CoachingGeminiProvider
from app.modules.coaching.schemas import parse_output

OUTPUT = {
    "answer": "Prepare a checklist.",
    "observations": [{"text": "A verified source.", "source_ids": ["S1"]}],
    "hypotheses": [],
    "clarifying_questions": [],
    "suggestions": [{"kind": "CREATE_WORK", "text": "Ask QA."}],
    "limitations": ["Advisory only."],
}


def test_source_permissions_are_batched_and_check_exact_shared_version():
    from unittest.mock import MagicMock
    from uuid import uuid4

    from app.modules.coaching.context import ContextBuilder

    identifier = uuid4()
    session = MagicMock()
    session.execute.return_value = [(identifier, 3)]
    old = [{"kind": "preparation", "id": str(identifier), "version": "1"}]
    current = [{"kind": "preparation", "id": str(identifier), "version": "3"}]
    result = ContextBuilder(session).permitted_many([old, current] * 10)
    assert result == [False, True] * 10
    assert session.execute.call_count == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"score": 5},
        {"answer": ""},
        {"answer": "x" * 1201},
        {"answer": "bad\x00text"},
        {"observations": [{"text": "Claim", "source_ids": ["database-uuid"]}]},
        {"suggestions": [{"kind": "UPDATE_SCORE", "text": "Do it"}]},
        {"limitations": []},
        {"answer": 123},
    ],
)
def test_schema_rejects_unbounded_or_unsupported_advice(changes):
    with pytest.raises((ValueError, ValidationError)):
        parse_output(json.dumps({**OUTPUT, **changes}))


@pytest.mark.parametrize("raw", ['{"answer": "a", "answer": "b"}', '{"answer": NaN}', "x" * 24001])
def test_json_duplicate_nonfinite_and_byte_limits(raw):
    with pytest.raises(ValueError):
        parse_output(raw)


@pytest.mark.parametrize(
    "status,finish,raw,code",
    [
        (200, "STOP", json.dumps(OUTPUT), None),
        (200, "MAX_TOKENS", json.dumps(OUTPUT), "provider_blocked"),
        (200, "STOP", "not json", "provider_invalid_output"),
        (429, "STOP", "", "provider_quota"),
        (403, "STOP", "", "provider_configuration"),
    ],
)
def test_coaching_real_sdk_offline_transport(monkeypatch, caplog, status, finish, raw, code):
    calls, closed = [], []
    real = genai.Client

    async def handler(request):
        calls.append(json.loads(request.content))
        if status != 200:
            return httpx.Response(status, json={"error": {"code": status, "message": "SECRET"}})
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": finish, "content": {"parts": [{"text": raw}], "role": "model"}}
                ],
                "modelVersion": "offline",
            },
        )

    def client(**kwargs):
        options = kwargs["http_options"]
        assert options.timeout == 5000 and options.retry_options.attempts == 1
        transport = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        options.httpx_async_client = transport
        sdk = real(**kwargs)
        original = sdk.aio.aclose

        async def close():
            await original()
            await transport.aclose()
            closed.append(True)

        sdk.aio.aclose = close
        return sdk

    monkeypatch.setattr(genai, "Client", client)
    provider = CoachingGeminiProvider(
        Settings(
            _env_file=None,
            gemini_enabled=True,
            gemini_api_key="offline-key",
            gemini_model="offline",
            gemini_timeout_seconds=5,
        )
    )
    if code:
        with pytest.raises(ProviderError, match=code):
            provider.generate({"context": {"sources": []}})
    else:
        assert provider.generate({"context": {"sources": []}}).output.answer == OUTPUT["answer"]
    assert len(calls) == 1 and closed == [True]
    assert not calls[0].get("tools")
    assert calls[0]["generationConfig"]["responseJsonSchema"]["additionalProperties"] is False
    assert "SECRET" not in caplog.text and "offline-key" not in caplog.text
