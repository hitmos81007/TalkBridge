"""
Deterministic synthetic PCM fixture tests for audio normalization, downmixing,
resampling, and fixed-size frame chunking. Zero disk I/O.
"""

import math
import struct

import pytest

from app.audio_utils import AudioFrameChunker, PcmFrame, downmix_to_mono_int16, resample_pcm_int16


def _sine_wave_pcm(freq_hz: float, sample_rate: int, duration_ms: int, channels: int = 1, amp: int = 8000) -> bytes:
    total_samples = (sample_rate * duration_ms) // 1000
    frames: list[int] = []
    for i in range(total_samples):
        val = int(amp * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
        for _ in range(channels):
            frames.append(val)
    return struct.pack(f"<{len(frames)}h", *frames)


def test_stereo_downmix_to_mono_preserves_length_without_overflow():
    stereo = _sine_wave_pcm(440.0, 48000, 20, channels=2, amp=30000)
    mono = downmix_to_mono_int16(stereo, num_channels=2)
    assert len(mono) == len(stereo) // 2
    samples = struct.unpack(f"<{len(mono) // 2}h", mono)
    assert max(abs(s) for s in samples) <= 32767


def test_resample_16khz_to_48khz_produces_exact_sample_count():
    pcm_16k = _sine_wave_pcm(500.0, 16000, 20, channels=1)
    pcm_48k = resample_pcm_int16(pcm_16k, src_rate=16000, dst_rate=48000, num_channels=1)
    # 20ms @ 48kHz mono = 960 samples = 1920 bytes
    assert len(pcm_48k) == 960 * 2


def test_audio_frame_chunker_buffers_partial_frames_and_clears():
    chunker = AudioFrameChunker(target_sample_rate=48000, target_channels=1, frame_duration_ms=20)
    # Feed 10ms @ 16kHz twice -> should emit 1 complete 20ms @ 48kHz frame
    pcm_10ms = _sine_wave_pcm(440.0, 16000, 10)
    f1 = PcmFrame(data=pcm_10ms, sample_rate=16000, num_channels=1, samples_per_channel=160)
    assert chunker.push(f1) == []

    emitted = chunker.push(f1)
    assert len(emitted) == 1
    assert emitted[0].sample_rate == 48000
    assert emitted[0].samples_per_channel == 960

    chunker.clear()
    assert len(chunker._buffer) == 0


def test_pcm_frame_rejects_corrupted_byte_length():
    with pytest.raises(ValueError, match="PCM byte length mismatch"):
        PcmFrame(data=b"\x00\x01", sample_rate=48000, num_channels=1, samples_per_channel=960)
