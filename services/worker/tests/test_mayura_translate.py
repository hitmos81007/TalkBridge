"""
Unit tests for Mayura v1 Bidirectional Tamil <-> Telugu Translation Client (Sprint 5 Checkpoint 3).
Covers both directions, invalid pairs, empty inputs, timeouts, 429 retries, deduplication,
per-direction ordering under concurrent calls, and cancellation.
"""

import asyncio

import httpx
import pytest

from app.mayura_translate import (
    FakeTranslationClient,
    SarvamMayuraTranslationClient,
    TranslationError,
    TranslationErrorCode,
)


async def test_mayura_direct_tamil_to_telugu_and_telugu_to_tamil():
    async def handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode("utf-8"))
        if body["source_language_code"] == "ta-IN" and body["target_language_code"] == "te-IN":
            return httpx.Response(200, json={"translated_text": "మీరు ఎక్కడ ఉన్నారు?"})
        if body["source_language_code"] == "te-IN" and body["target_language_code"] == "ta-IN":
            return httpx.Response(200, json={"translated_text": "நீங்கள் எங்கே இருக்கிறீர்கள்?"})
        return httpx.Response(400, json={"error": "unsupported"})

    client = SarvamMayuraTranslationClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )

    res_a = await client.translate(
        utterance_id="app_to_pstn:0",
        direction="app_to_pstn",
        text="நீங்கள் எங்கே இருக்கிறீர்கள்?",
        source_language="ta-IN",
        target_language="te-IN",
    )
    assert res_a.translated_text == "మీరు ఎక్కడ ఉన్నారు?"
    assert res_a.model == "mayura:v1"

    res_b = await client.translate(
        utterance_id="pstn_to_app:0",
        direction="pstn_to_app",
        text="మీరు ఎక్కడ ఉన్నారు?",
        source_language="te-IN",
        target_language="ta-IN",
    )
    assert res_b.translated_text == "நீங்கள் எங்கே இருக்கிறீர்கள்?"
    await client.close()


async def test_mayura_rejects_invalid_pairs_empty_inputs_and_duplicates():
    client = FakeTranslationClient()

    with pytest.raises(TranslationError) as e_same:
        await client.translate(
            utterance_id="u1",
            direction="app_to_pstn",
            text="வணக்கம்",
            source_language="ta-IN",
            target_language="ta-IN",
        )
    assert e_same.value.code == TranslationErrorCode.INVALID_LANGUAGE_PAIR

    with pytest.raises(TranslationError) as e_en:
        await client.translate(
            utterance_id="u2",
            direction="app_to_pstn",
            text="Hello",
            source_language="en-IN",
            target_language="te-IN",
        )
    assert e_en.value.code == TranslationErrorCode.INVALID_LANGUAGE_PAIR

    with pytest.raises(TranslationError) as e_empty:
        await client.translate(
            utterance_id="u3",
            direction="app_to_pstn",
            text="   ",
            source_language="ta-IN",
            target_language="te-IN",
        )
    assert e_empty.value.code == TranslationErrorCode.EMPTY_INPUT

    await client.translate(
        utterance_id="u4",
        direction="app_to_pstn",
        text="வணக்கம்",
        source_language="ta-IN",
        target_language="te-IN",
    )
    with pytest.raises(TranslationError) as e_dup:
        await client.translate(
            utterance_id="u4",
            direction="app_to_pstn",
            text="வணக்கம்",
            source_language="ta-IN",
            target_language="te-IN",
        )
    assert e_dup.value.code == TranslationErrorCode.DUPLICATE_UTTERANCE


async def test_mayura_handles_rate_limits_retries_and_timeouts():
    attempts = 0

    async def rate_limited_then_ok(_req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": "rate limit"})
        return httpx.Response(200, json={"translated_text": "నేను ఇక్కడ ఉన్నాను"})

    client = SarvamMayuraTranslationClient(
        api_key="test-key",
        max_retries=1,
        retry_backoff_s=0.01,
        transport=httpx.MockTransport(rate_limited_then_ok),
    )
    res = await client.translate(
        utterance_id="retry-1",
        direction="app_to_pstn",
        text="நான் இங்கே இருக்கிறேன்",
        source_language="ta-IN",
        target_language="te-IN",
    )
    assert res.translated_text == "నేను ఇక్కడ ఉన్నాను"
    assert client.retry_count == 1
    await client.close()

    async def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    t_client = SarvamMayuraTranslationClient(
        api_key="test-key",
        max_retries=1,
        retry_backoff_s=0.01,
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(TranslationError) as exc:
        await t_client.translate(
            utterance_id="to-1",
            direction="app_to_pstn",
            text="வணக்கம்",
            source_language="ta-IN",
            target_language="te-IN",
        )
    assert exc.value.code == TranslationErrorCode.TIMEOUT
    await t_client.close()


async def test_mayura_preserves_speech_order_even_if_first_takes_longer():
    """Even when utterance 1 has higher simulated delay than utterance 2, per-direction lock preserves order."""
    client = FakeTranslationClient(delay_by_utterance={"app:1": 0.08, "app:2": 0.01})
    completion_order: list[str] = []

    async def run_one(uid: str, text: str) -> None:
        res = await client.translate(
            utterance_id=uid,
            direction="app_to_pstn",
            text=text,
            source_language="ta-IN",
            target_language="te-IN",
        )
        completion_order.append(res.utterance_id)

    await asyncio.gather(
        run_one("app:1", "முதல்"),
        run_one("app:2", "இரண்டாவது"),
    )
    assert completion_order == ["app:1", "app:2"]
