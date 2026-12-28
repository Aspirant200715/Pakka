"""Sarvam adapter behaviour against a mocked transport: no network, no credits."""

import base64
import json

import httpx
import pytest

from app.services import sarvam as sarvam_mod
from app.services.sarvam import SarvamClient, SarvamError
from tests.conftest import make_settings


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(sarvam_mod.asyncio, "sleep", fake_sleep)
    return slept


def client_with(handler, **overrides) -> tuple[SarvamClient, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request, len(calls))

    settings = make_settings(sarvam_api_key="sk-test-secret", **overrides)
    http = httpx.AsyncClient(base_url="https://api.sarvam.test", transport=httpx.MockTransport(wrapped))
    return SarvamClient(settings, http=http), calls


async def test_auth_header_and_stt_fields():
    def handler(req, n):
        return httpx.Response(
            200, json={"request_id": "r1", "transcript": "keyboard 1500", "language_code": "kn-IN"}
        )

    c, calls = client_with(handler)
    t = await c.transcribe(b"RIFF....", filename="a.webm", mime="audio/webm", language="kn-IN")
    assert t.text == "keyboard 1500" and t.language_code == "kn-IN"
    req = calls[0]
    assert req.url.path == "/speech-to-text"
    assert req.headers["api-subscription-key"] == "sk-test-secret"
    body = req.content.decode("latin-1")
    assert 'name="model"\r\n\r\nsaaras:v4' in body
    assert 'name="language_code"\r\n\r\nkn-IN' in body


async def test_unsupported_language_is_rejected_before_any_call():
    c, calls = client_with(lambda req, n: httpx.Response(200, json={}))
    with pytest.raises(SarvamError) as e:
        await c.translate("hi", source="en-IN", target="ta-IN")
    assert e.value.code == "LANGUAGE_UNSUPPORTED"
    assert calls == []


async def test_429_is_retried_honouring_retry_after(no_sleep):
    def handler(req, n):
        if n < 3:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={})
        return httpx.Response(200, json={"translated_text": "নমস্কার"})

    c, calls = client_with(handler)
    assert await c.translate("Hello", source="en-IN", target="bn-IN") == "নমস্কার"
    assert len(calls) == 3
    assert no_sleep == [2.0, 2.0]


async def test_429_gives_up_after_max_retries():
    c, calls = client_with(lambda req, n: httpx.Response(429, json={}))
    with pytest.raises(SarvamError) as e:
        await c.translate("Hello", source="en-IN", target="hi-IN")
    assert e.value.code == "SARVAM_RATE_LIMITED" and e.value.retryable
    assert len(calls) == 3  # 1 + max_retries(2)


async def test_post_5xx_is_not_retried_and_marked_outcome_unknown():
    c, calls = client_with(lambda req, n: httpx.Response(503, json={}))
    with pytest.raises(SarvamError) as e:
        await c.docai_extract(b"%PDF", filename="b.pdf", mime="application/pdf", schema={"type": "object"})
    assert e.value.outcome_unknown and not e.value.retryable
    assert len(calls) == 1


async def test_post_timeout_is_outcome_unknown_and_not_retried():
    def handler(req, n):
        raise httpx.ReadTimeout("slow", request=req)

    c, calls = client_with(handler)
    with pytest.raises(SarvamError) as e:
        await c.speak("Total 1800 rupees", language="hi-IN")
    assert e.value.code == "SARVAM_TIMEOUT" and e.value.outcome_unknown
    assert len(calls) == 1


async def test_connect_error_is_safe_to_retry():
    def handler(req, n):
        if n == 1:
            raise httpx.ConnectError("down", request=req)
        return httpx.Response(200, json={"translated_text": "ok"})

    c, calls = client_with(handler)
    assert await c.translate("x", source="en-IN", target="hi-IN") == "ok"
    assert len(calls) == 2


async def test_get_status_is_retried_on_5xx():
    def handler(req, n):
        return httpx.Response(502) if n == 1 else httpx.Response(200, json={"status": "running"})

    c, calls = client_with(handler)
    assert (await c.docai_status("job-1"))["status"] == "running"
    assert calls[0].url.path == "/doc-ai/v1/job/job-1/status"


@pytest.mark.parametrize(
    ("status", "code"), [(403, "SARVAM_AUTH"), (402, "SARVAM_CREDITS"), (422, "SARVAM_REJECTED")]
)
async def test_non_retryable_errors_map_to_codes_without_provider_body(status, code):
    c, calls = client_with(
        lambda req, n: httpx.Response(status, json={"error": {"message": "secret internals"}})
    )
    with pytest.raises(SarvamError) as e:
        await c.translate("x", source="en-IN", target="hi-IN")
    assert e.value.code == code
    assert "secret internals" not in e.value.message
    assert len(calls) == 1


async def test_chat_json_sends_structured_output_and_parses():
    def handler(req, n):
        payload = json.loads(req.content)
        assert payload["model"] == "sarvam-105b"
        assert payload["response_format"]["type"] == "json_schema"
        assert payload["response_format"]["json_schema"]["name"] == "quote"
        content = json.dumps({"items": []})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
        )

    c, _ = client_with(handler)
    assert await c.chat_json([{"role": "user", "content": "x"}], schema_name="quote", schema={}) == {
        "items": []
    }


@pytest.mark.parametrize(
    "choice",
    [
        {"message": {"content": "not json"}, "finish_reason": "stop"},
        {"message": {"content": "[1, 2]"}, "finish_reason": "stop"},
        {"message": {"content": None}, "finish_reason": "length"},
    ],
)
async def test_chat_json_rejects_invalid_or_truncated_output(choice):
    c, _ = client_with(lambda req, n: httpx.Response(200, json={"choices": [choice]}))
    with pytest.raises(SarvamError) as e:
        await c.chat_json([{"role": "user", "content": "x"}], schema_name="q", schema={})
    assert e.value.code in {"SARVAM_BAD_JSON", "SARVAM_TRUNCATED"}


async def test_unreadable_response_body_is_an_error():
    c, _ = client_with(lambda req, n: httpx.Response(200, content=b"<html>"))
    with pytest.raises(SarvamError) as e:
        await c.translate("x", source="en-IN", target="hi-IN")
    assert e.value.code == "SARVAM_BAD_RESPONSE"


async def test_tts_decodes_audio_and_uses_language_speaker():
    wav = b"RIFF0000WAVEfmt "

    def handler(req, n):
        payload = json.loads(req.content)
        assert payload["speaker"] == "roopa_bn_conversational"
        assert payload["model"] == "bulbul:v4-flash"
        return httpx.Response(200, json={"audios": [base64.b64encode(wav).decode()]})

    c, _ = client_with(handler)
    speech = await c.speak("মোট ১৮০০ টাকা", language="bn-IN")
    assert speech.audio == wav and speech.mime == "audio/wav"


async def test_tts_rejects_text_over_limit_without_calling():
    c, calls = client_with(lambda req, n: httpx.Response(200, json={}))
    with pytest.raises(SarvamError) as e:
        await c.speak("x" * 2501, language="en-IN")
    assert e.value.code == "TTS_TOO_LONG" and calls == []


async def test_decide_requires_answers_for_every_question():
    c, _ = client_with(
        lambda req, n: httpx.Response(200, json={"answers": {"a": {"type": "noul", "noul": 0.9}}})
    )
    with pytest.raises(SarvamError):
        await c.decide(
            "state", {"a": {"type": "noul", "instructions": "?"}, "b": {"type": "noul", "instructions": "?"}}
        )


async def test_api_key_never_appears_in_logs(caplog):
    c, _ = client_with(lambda req, n: httpx.Response(200, json={"translated_text": "ok"}))
    caplog.set_level("INFO")
    await c.translate("x", source="en-IN", target="hi-IN")
    assert "sk-test-secret" not in caplog.text
    assert any(r.getMessage() == "sarvam_call" for r in caplog.records)


async def test_docai_rejects_unsupported_language_before_submitting():
    c, calls = client_with(lambda req, n: httpx.Response(201, json={"job_id": "j"}))
    with pytest.raises(SarvamError) as e:
        await c.docai_extract(b"%PDF", filename="b.pdf", mime="application/pdf", schema={}, language="ta-IN")
    assert e.value.code == "LANGUAGE_UNSUPPORTED" and calls == []


async def test_docai_success_without_job_id_is_outcome_unknown():
    c, _ = client_with(lambda req, n: httpx.Response(201, json={"status": "pending"}))
    with pytest.raises(SarvamError) as e:
        await c.docai_extract(b"%PDF", filename="b.pdf", mime="application/pdf", schema={})
    assert e.value.outcome_unknown
