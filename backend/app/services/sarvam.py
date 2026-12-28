"""Server-only Sarvam adapter (blueprint p.12-13).

One shared httpx client, bounded concurrency, explicit timeouts. Request fields follow the
published API reference (docs.sarvam.ai/openapi/apis.json); nothing here is guessed.

Retry policy: only calls whose outcome is known are retried. A 429 was rejected before any
work was done, and a connect failure never reached Sarvam, so both are retried with backoff.
A timeout or 5xx after a POST was sent may already have been charged, so it raises
`SarvamError(outcome_unknown=True)` and the caller decides. GETs (job status/results) are
idempotent and retried on 5xx too.
"""

import asyncio
import base64
import json
import logging
import random
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings

log = logging.getLogger("pakka.sarvam")

DOC_AI_TERMINAL = {"completed", "partially_completed", "failed", "rejected"}


class SarvamError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = False,
        outcome_unknown: bool = False,
        provider_request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown
        self.provider_request_id = provider_request_id


@dataclass(frozen=True)
class Transcript:
    text: str
    language_code: str | None
    request_id: str | None


@dataclass(frozen=True)
class Speech:
    audio: bytes  # WAV
    mime: str
    request_id: str | None


def _status_error(resp: httpx.Response, endpoint: str) -> SarvamError:
    rid = _request_id(resp)
    status = resp.status_code
    if status in (401, 403):
        return SarvamError(
            "SARVAM_AUTH", "Sarvam rejected the API key.", status=status, provider_request_id=rid
        )
    if status == 402:
        return SarvamError(
            "SARVAM_CREDITS", "Sarvam credits are exhausted.", status=status, provider_request_id=rid
        )
    if status == 429:
        return SarvamError(
            "SARVAM_RATE_LIMITED",
            "Sarvam is rate limiting requests.",
            status=status,
            retryable=True,
            provider_request_id=rid,
        )
    if status in (400, 404, 409, 413, 415, 422):
        # Never surface the provider body to clients; log only a short code for debugging.
        log.warning(
            "sarvam_rejected", extra={"endpoint": endpoint, "status": status, "provider_code": _code(resp)}
        )
        return SarvamError(
            "SARVAM_REJECTED", "Sarvam could not process this input.", status=status, provider_request_id=rid
        )
    return SarvamError(
        "SARVAM_UNAVAILABLE",
        "Sarvam is temporarily unavailable.",
        status=status,
        retryable=True,
        provider_request_id=rid,
    )


def _request_id(resp: httpx.Response) -> str | None:
    rid = resp.headers.get("x-request-id") or resp.headers.get("request-id")
    if rid:
        return rid[:100]
    try:
        body = resp.json()
    except ValueError:
        return None
    return str(body.get("request_id"))[:100] if isinstance(body, dict) and body.get("request_id") else None


def _code(resp: httpx.Response) -> str | None:
    try:
        body = resp.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    err = body.get("error")
    code = err.get("code") if isinstance(err, dict) else body.get("code")
    return str(code)[:64] if code else None


def _retry_after(resp: httpx.Response | None, attempt: int) -> float:
    if resp is not None:
        header = resp.headers.get("retry-after")
        if header and header.isdigit():
            return min(float(header), 20.0)
    return min(0.5 * 2**attempt, 8.0) + random.uniform(0, 0.25)  # noqa: S311 (jitter, not crypto)


class SarvamClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        key = settings.sarvam_api_key.get_secret_value() if settings.sarvam_api_key else ""
        self.settings = settings
        self._http = http or httpx.AsyncClient(
            base_url=settings.sarvam_base_url,
            timeout=httpx.Timeout(settings.sarvam_read_timeout_s, connect=settings.sarvam_connect_timeout_s),
            limits=httpx.Limits(max_connections=settings.sarvam_max_concurrency * 2),
        )
        self._headers = {"api-subscription-key": key}
        self._sem = asyncio.Semaphore(settings.sarvam_max_concurrency)

    async def aclose(self) -> None:
        await self._http.aclose()

    # ---- transport -------------------------------------------------------------------------

    async def _send(
        self, method: str, path: str, *, units: dict | None = None, **kwargs: Any
    ) -> httpx.Response:
        idempotent = method == "GET"
        attempt = 0
        while True:
            started = time.perf_counter()
            resp: httpx.Response | None = None
            try:
                async with self._sem:
                    resp = await self._http.request(method, path, headers=self._headers, **kwargs)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as exc:
                # Request never reached Sarvam: safe to retry.
                error = SarvamError("SARVAM_UNREACHABLE", "Could not reach Sarvam.", retryable=True)
                self._log(path, None, started, units, error=type(exc).__name__)
            except httpx.TimeoutException as exc:
                self._log(path, None, started, units, error=type(exc).__name__)
                if not idempotent:
                    raise SarvamError(
                        "SARVAM_TIMEOUT",
                        "Sarvam did not answer in time.",
                        retryable=False,
                        outcome_unknown=True,
                    ) from exc
                error = SarvamError("SARVAM_TIMEOUT", "Sarvam did not answer in time.", retryable=True)
            except httpx.HTTPError as exc:
                self._log(path, None, started, units, error=type(exc).__name__)
                raise SarvamError(
                    "SARVAM_UNAVAILABLE", "Sarvam request failed.", outcome_unknown=not idempotent
                ) from exc
            else:
                self._log(path, resp, started, units)
                if resp.is_success:
                    return resp
                error = _status_error(resp, path)
                if resp.status_code >= 500 and not idempotent:
                    error.outcome_unknown = True
                    error.retryable = False
                    raise error
                if resp.status_code != 429 and not (resp.status_code >= 500 and idempotent):
                    raise error

            if attempt >= self.settings.sarvam_max_retries:
                raise error
            await asyncio.sleep(_retry_after(resp, attempt))
            attempt += 1

    def _log(self, path, resp, started, units, error: str | None = None) -> None:
        log.info(
            "sarvam_call",
            extra={
                "endpoint": path,
                "status": resp.status_code if resp is not None else None,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                "provider_request_id": _request_id(resp) if resp is not None else None,
                "units": units or {},
                "error_type": error,
            },
        )

    @staticmethod
    def _json(resp: httpx.Response) -> dict:
        try:
            body = resp.json()
        except ValueError as exc:
            raise SarvamError("SARVAM_BAD_RESPONSE", "Sarvam returned an unreadable response.") from exc
        if not isinstance(body, dict):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Sarvam returned an unexpected response.")
        return body

    def _check_language(self, code: str) -> None:
        if code not in self.settings.languages:
            raise SarvamError("LANGUAGE_UNSUPPORTED", f"Language {code} is not enabled.")

    # ---- speech to text: POST /speech-to-text --------------------------------------------

    async def transcribe(
        self, audio: bytes, *, filename: str, mime: str, language: str | None = None, mode: str = "transcribe"
    ) -> Transcript:
        data = {"model": self.settings.sarvam_stt_model, "mode": mode}
        if language:
            self._check_language(language)
            data["language_code"] = language
        else:
            data["language_code"] = "unknown"  # Saaras auto-detects
        resp = await self._send(
            "POST",
            "/speech-to-text",
            files={"file": (filename, audio, mime)},
            data=data,
            units={"audio_bytes": len(audio)},
        )
        body = self._json(resp)
        text = body.get("transcript")
        if not isinstance(text, str):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Transcript missing from Sarvam response.")
        return Transcript(
            text=text, language_code=body.get("language_code"), request_id=body.get("request_id")
        )

    # ---- chat completions: POST /v2/chat/completions -------------------------------------

    async def chat_json(
        self,
        messages: list[dict],
        *,
        schema_name: str,
        schema: dict,
        max_tokens: int = 2048,
        temperature: float = 0,
    ) -> dict:
        """Structured output only; the caller validates the result with Pydantic."""
        payload: dict[str, Any] = {
            "model": self.settings.sarvam_llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning_effort": self.settings.sarvam_llm_reasoning,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": schema, "strict": True},
            },
        }
        chars = sum(len(str(m.get("content", ""))) for m in messages)
        resp = await self._send("POST", "/v2/chat/completions", json=payload, units={"input_chars": chars})
        body = self._json(resp)
        try:
            choice = body["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SarvamError("SARVAM_BAD_RESPONSE", "Chat response missing content.") from exc
        if choice.get("finish_reason") == "length" or not content:
            raise SarvamError("SARVAM_TRUNCATED", "Model output was cut off before finishing.")
        try:
            parsed = json.loads(content)
        except ValueError as exc:
            raise SarvamError("SARVAM_BAD_JSON", "Model did not return valid JSON.") from exc
        if not isinstance(parsed, dict):
            raise SarvamError("SARVAM_BAD_JSON", "Model did not return a JSON object.")
        return parsed

    # ---- translate: POST /translate ------------------------------------------------------

    async def translate(self, text: str, *, source: str, target: str) -> str:
        self._check_language(source)
        self._check_language(target)
        if source == target:
            return text
        payload = {
            "input": text,
            "source_language_code": source,
            "target_language_code": target,
            "model": self.settings.sarvam_translate_model,
            "mode": "formal",
            "numerals_format": "international",  # keep amounts as 0-9 digits
        }
        resp = await self._send("POST", "/translate", json=payload, units={"chars": len(text)})
        out = self._json(resp).get("translated_text")
        if not isinstance(out, str):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Translation missing from Sarvam response.")
        return out

    # ---- text to speech: POST /text-to-speech --------------------------------------------

    async def speak(self, text: str, *, language: str, speaker: str | None = None) -> Speech:
        self._check_language(language)
        if not text.strip():
            raise SarvamError("TTS_EMPTY", "Nothing to read aloud.")
        if len(text) > 2500:
            raise SarvamError("TTS_TOO_LONG", "Read-back text exceeds 2,500 characters.")
        payload = {
            "text": text,
            "language_code": language,
            "model": self.settings.sarvam_tts_model,
            "speaker": speaker or self.settings.sarvam_tts_speakers.get(language),
            "output_audio_codec": "wav",
        }
        resp = await self._send("POST", "/text-to-speech", json=payload, units={"chars": len(text)})
        body = self._json(resp)
        audios = body.get("audios")
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Audio missing from Sarvam response.")
        try:
            audio = b"".join(base64.b64decode(a, validate=True) for a in audios)
        except ValueError as exc:
            raise SarvamError("SARVAM_BAD_RESPONSE", "Sarvam returned undecodable audio.") from exc
        return Speech(audio=audio, mime="audio/wav", request_id=body.get("request_id"))

    # ---- Document AI: async extract job --------------------------------------------------

    async def docai_extract(
        self,
        document: bytes,
        *,
        filename: str,
        mime: str,
        schema: dict,
        language: str = "en-IN",
        instructions: str | None = None,
    ) -> str:
        """Submit an extract job and return Sarvam's job_id. Poll with docai_status/docai_results."""
        self._check_language(language)
        data = {"schema": json.dumps(schema), "language": language, "output_format": "json"}
        if instructions:
            data["instructions"] = instructions[:8000]
        resp = await self._send(
            "POST",
            "/doc-ai/v1/job/extract",
            files={"file": (filename, document, mime)},
            data=data,
            units={"doc_bytes": len(document)},
        )
        job_id = self._json(resp).get("job_id")
        # A 2xx without a job id may have created (and billed) a job we cannot poll: never auto-resubmit.
        if not isinstance(job_id, str) or not job_id:
            raise SarvamError(
                "SARVAM_BAD_RESPONSE", "Document AI did not return a job id.", outcome_unknown=True
            )
        return job_id

    async def docai_status(self, job_id: str) -> dict:
        return self._json(await self._send("GET", f"/doc-ai/v1/job/{job_id}/status"))

    async def docai_results(self, job_id: str) -> dict:
        return self._json(await self._send("GET", f"/doc-ai/v1/job/{job_id}/results"))

    # ---- Decisions (Prism): POST /v2/systemone -------------------------------------------

    async def decide(self, state: str | dict | list, questions: dict[str, dict]) -> dict[str, dict]:
        payload = {"model": self.settings.sarvam_decision_model, "state": state, "questions": questions}
        resp = await self._send("POST", "/v2/systemone", json=payload, units={"questions": len(questions)})
        answers = self._json(resp).get("answers")
        if not isinstance(answers, dict) or set(answers) != set(questions):
            raise SarvamError("SARVAM_BAD_RESPONSE", "Decision answers do not match the questions asked.")
        return answers
