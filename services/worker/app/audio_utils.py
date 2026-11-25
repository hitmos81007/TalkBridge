"""
In-memory transient PCM frame processing utilities.
Handles mono downmixing, sample-rate conversion, and deterministic frame chunking.
Strictly avoids persisting raw audio to disk.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PcmFrame:
    """Immutable in-memory 16-bit signed linear PCM audio frame."""

    data: bytes
    sample_rate: int
    num_channels: int
    samples_per_channel: int

    def __post_init__(self) -> None:
        expected_bytes = self.samples_per_channel * self.num_channels * 2
        if len(self.data) != expected_bytes:
            raise ValueError(
                f"PCM byte length mismatch: expected {expected_bytes} bytes "
                f"({self.samples_per_channel} samples x {self.num_channels} ch x 2), got {len(self.data)}"
            )


def downmix_to_mono_int16(data: bytes, num_channels: int) -> bytes:
    """Converts interleaved int16 PCM from N channels to 1 mono channel without int16 overflow."""
    if num_channels <= 0:
        raise ValueError("num_channels must be >= 1")
    if num_channels == 1:
        return data
    samples = np.frombuffer(data, dtype=np.int16)
    if len(samples) % num_channels != 0:
        raise ValueError("Interleaved PCM length is not divisible by num_channels")
    reshaped = samples.reshape(-1, num_channels).astype(np.int32)
    mono = np.clip(reshaped.mean(axis=1), -32768, 32767).astype(np.int16)
    return mono.tobytes()


def resample_pcm_int16(
    data: bytes,
    src_rate: int,
    dst_rate: int,
    num_channels: int = 1,
) -> bytes:
    """Resamples int16 PCM audio deterministically in memory using linear interpolation."""
    if src_rate <= 0 or dst_rate <= 0:
        raise ValueError("Sample rates must be positive")
    mono_bytes = downmix_to_mono_int16(data, num_channels)
    if src_rate == dst_rate or not mono_bytes:
        return mono_bytes

    src_arr = np.frombuffer(mono_bytes, dtype=np.int16).astype(np.float32)
    src_len = len(src_arr)
    if src_len == 0:
        return b""
    dst_len = max(1, round(src_len * dst_rate / src_rate))
    src_positions = np.arange(src_len, dtype=np.float32)
    dst_positions = np.linspace(0, max(0, src_len - 1), num=dst_len, dtype=np.float32)
    resampled = np.interp(dst_positions, src_positions, src_arr)
    clipped = np.clip(np.rint(resampled), -32768, 32767).astype(np.int16)
    return clipped.tobytes()


class AudioFrameChunker:
    """
    Normalizes incoming PCM frames into fixed-duration mono int16 PcmFrames
    (e.g., 20 ms at 48 kHz = 960 samples = 1920 bytes).
    """

    def __init__(
        self,
        *,
        target_sample_rate: int = 48000,
        target_channels: int = 1,
        frame_duration_ms: int = 20,
    ) -> None:
        if target_channels != 1:
            raise ValueError("Bridge canonical PCM format supports mono (1 channel) only")
        self.target_sample_rate = target_sample_rate
        self.target_channels = target_channels
        self.frame_duration_ms = frame_duration_ms
        self.samples_per_frame = (target_sample_rate * frame_duration_ms) // 1000
        self.bytes_per_frame = self.samples_per_frame * 2
        self._buffer = bytearray()

    def push(self, frame: PcmFrame) -> list[PcmFrame]:
        """Normalizes a frame and emits zero or more fixed-size canonical PcmFrames."""
        normalized = resample_pcm_int16(
            frame.data,
            src_rate=frame.sample_rate,
            dst_rate=self.target_sample_rate,
            num_channels=frame.num_channels,
        )
        if not normalized:
            return []

        self._buffer.extend(normalized)
        out: list[PcmFrame] = []
        while len(self._buffer) >= self.bytes_per_frame:
            chunk = bytes(self._buffer[: self.bytes_per_frame])
            del self._buffer[: self.bytes_per_frame]
            out.append(
                PcmFrame(
                    data=chunk,
                    sample_rate=self.target_sample_rate,
                    num_channels=1,
                    samples_per_channel=self.samples_per_frame,
                )
            )
        return out

    def clear(self) -> None:
        """Drops any buffered partial PCM samples immediately."""
        self._buffer.clear()
