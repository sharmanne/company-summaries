"""Calls Gemini, saving every request and response so summaries can be re-scored without calling the model again."""

import hashlib
import json
import os
import time
from datetime import UTC, datetime
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from summarizer.data import ROOT

RESPONSES_DIR = ROOT / "runs" / "responses"
RETRYABLE = {429, 500, 503, 504}
MAX_ATTEMPTS = 6

load_dotenv(ROOT / ".env")
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
MIN_SECONDS_BETWEEN_CALLS = float(os.environ.get("GEMINI_MIN_INTERVAL", "6.5"))  # free tiers allow ~10 requests/minute


class DailyQuotaError(Exception):
    """The free tier's requests-per-day limit is used up; retrying before it resets only wastes time."""


_client: genai.Client | None = None
_last_call = 0.0


def _get_client() -> genai.Client:
    global _client  # noqa: PLW0603
    if _client is None:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise SystemExit("Set GEMINI_API_KEY in .env (see .env.example).")
        # v1beta is the API version that accepts thinking settings; the timeout turns a stuck call into a retryable 504.
        _client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta", timeout=120_000))
    return _client


def _wait_for_rate_limit() -> None:
    global _last_call  # noqa: PLW0603
    wait = MIN_SECONDS_BETWEEN_CALLS - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


def complete(
    system: str,
    prompt: str,
    *,
    tag: str,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.2,
    thinking_budget: int | None = 0,
    json_schema: dict[str, Any] | None = None,
    cached_only: bool = False,
) -> dict[str, Any] | None:
    """Return the saved response for this exact request if there is one, otherwise call the model and save it.

    `tag` names the file (for example "v1-facts/SYN-000029"); the hash of the request makes a changed prompt or model
    a new call rather than a stale cache hit. With `cached_only`, a request that was never made returns None.
    """
    request: dict[str, Any] = {
        "model": model,
        "system": system,
        "prompt": prompt,
        "temperature": temperature,
        "thinkingBudget": thinking_budget,
    }
    if json_schema is not None:
        request["jsonSchema"] = json_schema
    digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:12]
    path = RESPONSES_DIR / f"{tag}-{digest}.json"
    if path.is_file():
        return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
    if cached_only:
        return None

    config = types.GenerateContentConfig(system_instruction=system, temperature=temperature, seed=0)
    if thinking_budget is not None:
        config.thinking_config = types.ThinkingConfig(thinking_budget=thinking_budget)
    if json_schema is not None:
        config.response_mime_type = "application/json"
        config.response_json_schema = json_schema
    response = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        _wait_for_rate_limit()
        try:
            response = _get_client().models.generate_content(model=model, contents=prompt, config=config)
            break
        except errors.APIError as error:
            if error.code == 429 and "PerDay" in str(error):
                raise DailyQuotaError(str(error)) from error
            if error.code not in RETRYABLE or attempt == MAX_ATTEMPTS:
                raise
            backoff = min(90, 10 * 2 ** (attempt - 1))
            print(f"  {tag}: HTTP {error.code}, retrying in {backoff}s")
            time.sleep(backoff)
    assert response is not None  # noqa: S101

    usage = response.usage_metadata
    record = {
        "tag": tag,
        "request": request,
        "text": (response.text or "").strip(),
        "finishReason": str(response.candidates[0].finish_reason) if response.candidates else None,
        "usage": {
            "promptTokens": usage.prompt_token_count if usage else None,
            "outputTokens": usage.candidates_token_count if usage else None,
            "thinkingTokens": usage.thoughts_token_count if usage else None,
            "totalTokens": usage.total_token_count if usage else None,
        },
        "modelVersion": response.model_version,
        "createdAt": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return {**record, "cached": False}
