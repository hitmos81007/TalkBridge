"""
Privacy-preserving latency and reliability telemetry for TalkBridge interpreter worker.
Records timestamps, latencies, queue depths, and error counters ONLY.
Strictly forbids storing or logging spoken words, transcripts, phone numbers, or secrets.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 2)


@dataclass
class UtteranceTimingRecord:
    """Technical timing record for one utterance without any conversational content."""

    utterance_id: str
    direction: str
    stt_final_latency_ms: float | None = None
    translation_latency_ms: float | None = None
    tts_ttfc_ms: float | None = None
    playback_start_latency_ms: float | None = None
    end_to_end_latency_ms: float | None = None


@dataclass
class PipelineMetricsTracker:
    """Aggregates pipeline timings, queue depths, and provider error counters safely."""

    records: list[UtteranceTimingRecord] = field(default_factory=list)
    queue_depths: dict[str, int] = field(default_factory=lambda: {"app_to_pstn": 0, "pstn_to_app": 0})
    provider_errors: dict[str, int] = field(default_factory=lambda: {"stt": 0, "translate": 0, "tts": 0})
    retries: dict[str, int] = field(default_factory=lambda: {"stt": 0, "translate": 0, "tts": 0})
    utterances_completed: dict[str, int] = field(default_factory=lambda: {"app_to_pstn": 0, "pstn_to_app": 0})
    utterances_dropped_fail_closed: int = 0

    def record_utterance(self, rec: UtteranceTimingRecord) -> None:
        self.records.append(rec)
        if len(self.records) > 500:
            del self.records[: len(self.records) - 500]
        self.utterances_completed[rec.direction] = self.utterances_completed.get(rec.direction, 0) + 1

    def set_queue_depth(self, direction: str, depth: int) -> None:
        self.queue_depths[direction] = depth

    def increment_error(self, stage: str) -> None:
        self.provider_errors[stage] = self.provider_errors.get(stage, 0) + 1

    def increment_retry(self, stage: str) -> None:
        self.retries[stage] = self.retries.get(stage, 0) + 1

    def summary(self) -> dict[str, object]:
        stt_vals = [r.stt_final_latency_ms for r in self.records if r.stt_final_latency_ms is not None]
        tr_vals = [r.translation_latency_ms for r in self.records if r.translation_latency_ms is not None]
        tts_vals = [r.tts_ttfc_ms for r in self.records if r.tts_ttfc_ms is not None]
        pb_vals = [r.playback_start_latency_ms for r in self.records if r.playback_start_latency_ms is not None]
        e2e_vals = [r.end_to_end_latency_ms for r in self.records if r.end_to_end_latency_ms is not None]

        return {
            "utterances_completed": dict(self.utterances_completed),
            "utterances_dropped_fail_closed": self.utterances_dropped_fail_closed,
            "queue_depths": dict(self.queue_depths),
            "provider_errors": dict(self.provider_errors),
            "retries": dict(self.retries),
            "latency_ms": {
                "stt_final_p50": _percentile(stt_vals, 50),
                "stt_final_p90": _percentile(stt_vals, 90),
                "translation_p50": _percentile(tr_vals, 50),
                "translation_p90": _percentile(tr_vals, 90),
                "tts_ttfc_p50": _percentile(tts_vals, 50),
                "tts_ttfc_p90": _percentile(tts_vals, 90),
                "playback_start_p50": _percentile(pb_vals, 50),
                "playback_start_p90": _percentile(pb_vals, 90),
                "end_to_end_p50": _percentile(e2e_vals, 50),
                "end_to_end_p90": _percentile(e2e_vals, 90),
            },
        }
