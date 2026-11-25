"""
Mayura v1 Bidirectional Tamil <-> Telugu Translation Client.
Supports direct ta-IN -> te-IN and te-IN -> ta-IN translation using https://api.sarvam.ai/translate,
preserving per-direction utterance order, deduplication by utterance ID, bounded retries,
and clean cancellation on call hang-up.

Privacy: Never logs or persists input text or translated text.
"""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

import httpx

logger = logging.getLogger("talkbridge.worker.mayura")

SARVAM_TRANSLATE_URL = "https://api.sarvam.ai/translate"
SUPPORTED_DIRECTIONS: frozenset[tuple[str, str]] = frozenset({("ta-IN", "te-IN"), ("te-IN", "ta-IN")})
ALLOWED_MODES: frozenset[str] = frozenset({"formal", "modern-colloquial", "classic-colloquial", "code-mixed"})
MAX_INPUT_CHARS = 1000


class TranslationErrorCode(StrEnum):
    INVALID_LANGUAGE_PAIR = "invalid_language_pair"
    EMPTY_INPUT = "empty_input"
    INPUT_TOO_LONG = "input_too_long"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    PROVIDER_ERROR = "provider_error"
    DUPLICATE_UTTERANCE = "duplicate_utterance"


class TranslationError(Exception):
    """Typed translation failure without leaking conversational text."""

    def __init__(self, code: TranslationErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class TranslationResult:
    """Output from bidirectional Tamil <-> Telugu translation."""

    utterance_id: str
    direction: str
    source_language: str
    target_language: str
    source_text: str
    translated_text: str
    model: str
    latency_ms: float
    sequence_num: int


def validate_language_pair(source_language: str, target_language: str) -> None:
    """Rejects same-language, English-substituted, or unsupported pairs."""
    if source_language == target_language:
        raise TranslationError(
            TranslationErrorCode.INVALID_LANGUAGE_PAIR,
            f"Source and target language cannot match ({source_language})",
        )
    if (source_language, target_language) not in SUPPORTED_DIRECTIONS:
        raise TranslationError(
            TranslationErrorCode.INVALID_LANGUAGE_PAIR,
            f"Unsupported translation pair {source_language} -> {target_language}",
        )


class TranslationClient(ABC):
    """Abstract async translation client contract."""

    @abstractmethod
    async def translate(
        self,
        *,
        utterance_id: str,
        direction: str,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult: ...

    @abstractmethod
    async def close(self) -> None: ...


class SarvamMayuraTranslationClient(TranslationClient):
    """
    Reuses an authenticated httpx.AsyncClient for low-latency Mayura v1 translations.
    Preserves per-direction strict speech ordering and utterance deduplication.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "mayura:v1",
        mode: str = "modern-colloquial",
        timeout_s: float = 8.0,
        max_retries: int = 2,
        retry_backoff_s: float = 0.3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("SARVAM_API_KEY is required for Mayura translation")
        if mode not in ALLOWED_MODES:
            raise ValueError(f"Invalid Mayura translation mode '{mode}'")
        self._api_key = api_key
        self.model = model
        self.mode = mode
        self.max_retries = max_retries
        self.retry_backoff_s = retry_backoff_s
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=4.0, read=timeout_s, write=4.0, pool=4.0),
            headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
            transport=transport,
        )
        self._seen_utterance_ids: set[str] = set()
        self._direction_locks: dict[str, asyncio.Lock] = {}
        self._direction_seq: dict[str, int] = {}

        # Technical counters only
        self.request_count = 0
        self.retry_count = 0
        self.error_count = 0

    def _get_direction_lock(self, direction: str) -> asyncio.Lock:
        lock = self._direction_locks.get(direction)
        if lock is None:
            lock = asyncio.Lock()
            self._direction_locks[direction] = lock
        return lock

    async def translate(
        self,
        *,
        utterance_id: str,
        direction: str,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult:
        validate_language_pair(source_language, target_language)

        cleaned = text.strip()
        if not cleaned:
            raise TranslationError(TranslationErrorCode.EMPTY_INPUT, "Cannot translate empty transcript")
        if len(cleaned) > MAX_INPUT_CHARS:
            raise TranslationError(
                TranslationErrorCode.INPUT_TOO_LONG,
                f"Utterance exceeds max length ({MAX_INPUT_CHARS} chars)",
            )

        if utterance_id in self._seen_utterance_ids:
            raise TranslationError(
                TranslationErrorCode.DUPLICATE_UTTERANCE,
                f"Duplicate utterance_id '{utterance_id}' rejected",
            )
        self._seen_utterance_ids.add(utterance_id)

        # Serialize calls within each conversation direction so output speech stays in strict order
        lock = self._get_direction_lock(direction)
        async with lock:
            seq = self._direction_seq.get(direction, 0) + 1
            self._direction_seq[direction] = seq
            return await self._execute_with_retries(
                utterance_id=utterance_id,
                direction=direction,
                cleaned=cleaned,
                source_language=source_language,
                target_language=target_language,
                sequence_num=seq,
            )

    async def _execute_with_retries(
        self,
        *,
        utterance_id: str,
        direction: str,
        cleaned: str,
        source_language: str,
        target_language: str,
        sequence_num: int,
    ) -> TranslationResult:
        payload = {
            "input": cleaned,
            "source_language_code": source_language,
            "target_language_code": target_language,
            "model": self.model,
            "mode": self.mode,
        }
        last_err: TranslationError | None = None

        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            self.request_count += 1
            try:
                res = await self._client.post(SARVAM_TRANSLATE_URL, json=payload)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                if res.status_code == 200:
                    data = res.json()
                    translated = str(data.get("translated_text") or "").strip()
                    if not translated:
                        raise TranslationError(
                            TranslationErrorCode.PROVIDER_ERROR,
                            "Mayura returned empty translated_text",
                        )
                    return TranslationResult(
                        utterance_id=utterance_id,
                        direction=direction,
                        source_language=source_language,
                        target_language=target_language,
                        source_text=cleaned,
                        translated_text=translated,
                        model=self.model,
                        latency_ms=latency_ms,
                        sequence_num=sequence_num,
                    )
                if res.status_code == 429:
                    last_err = TranslationError(TranslationErrorCode.RATE_LIMITED, "Sarvam translate rate limited")
                elif 500 <= res.status_code < 600:
                    last_err = TranslationError(
                        TranslationErrorCode.PROVIDER_ERROR,
                        f"Sarvam translate HTTP {res.status_code}",
                    )
                else:
                    self.error_count += 1
                    raise TranslationError(
                        TranslationErrorCode.PROVIDER_ERROR,
                        f"Sarvam translate non-retryable HTTP {res.status_code}",
                    )
            except httpx.TimeoutException:
                last_err = TranslationError(TranslationErrorCode.TIMEOUT, "Sarvam translate timed out")
            except httpx.HTTPError as exc:
                last_err = TranslationError(
                    TranslationErrorCode.PROVIDER_ERROR,
                    f"Sarvam translate network error: {type(exc).__name__}",
                )

            self.error_count += 1
            if attempt < self.max_retries:
                self.retry_count += 1
                await asyncio.sleep(self.retry_backoff_s * (attempt + 1))

        assert last_err is not None
        raise last_err

    async def close(self) -> None:
        await self._client.aclose()


class FakeTranslationClient(TranslationClient):
    """Deterministic fake translator supporting Tamil <-> Telugu, delays, and failure injection."""

    def __init__(
        self,
        *,
        simulated_delay_s: float = 0.0,
        delay_by_utterance: dict[str, float] | None = None,
        fail_with: TranslationError | None = None,
    ) -> None:
        self.simulated_delay_s = simulated_delay_s
        self.delay_by_utterance = delay_by_utterance or {}
        self.fail_with = fail_with
        self._seen: set[str] = set()
        self._locks: dict[str, asyncio.Lock] = {}
        self._seqs: dict[str, int] = {}
        self.calls: list[dict[str, str]] = []
        self.closed = False

    async def translate(
        self,
        *,
        utterance_id: str,
        direction: str,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult:
        validate_language_pair(source_language, target_language)
        cleaned = text.strip()
        if not cleaned:
            raise TranslationError(TranslationErrorCode.EMPTY_INPUT, "Empty input")
        if utterance_id in self._seen:
            raise TranslationError(TranslationErrorCode.DUPLICATE_UTTERANCE, "Duplicate utterance")
        self._seen.add(utterance_id)

        lock = self._locks.setdefault(direction, asyncio.Lock())
        async with lock:
            seq = self._seqs.get(direction, 0) + 1
            self._seqs[direction] = seq
            delay = self.delay_by_utterance.get(utterance_id, self.simulated_delay_s)
            if delay > 0:
                await asyncio.sleep(delay)
            if self.fail_with is not None:
                raise self.fail_with
            self.calls.append({"utterance_id": utterance_id, "direction": direction})
            translated = f"[{target_language}] {cleaned}"
            if source_language == "ta-IN" and target_language == "te-IN":
                translated = "నేను వస్తున్నాను" if "வருகிறேன்" in cleaned else f"తెలుగు: {cleaned}"
            elif source_language == "te-IN" and target_language == "ta-IN":
                translated = "நான் வருகிறேன்" if "వస్తున్నాను" in cleaned else f"தமிழ்: {cleaned}"
            return TranslationResult(
                utterance_id=utterance_id,
                direction=direction,
                source_language=source_language,
                target_language=target_language,
                source_text=cleaned,
                translated_text=translated,
                model="mayura:v1",
                latency_ms=max(1.0, delay * 1000.0),
                sequence_num=seq,
            )

    async def close(self) -> None:
        self.closed = True
