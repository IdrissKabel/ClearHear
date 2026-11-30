"""Real-time speech enhancement chain.

The processing pipeline is:

    spectral noise reduction -> voice EQ -> compression -> optional AGC -> limiter

All stages are streaming and stateful, so any block size can be fed to
:meth:`AudioProcessor.process` without discontinuities.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.signal import butter, sosfilt

from .filters import high_shelf, low_shelf, peaking_eq


@dataclass(frozen=True)
class ProcessorParams:
    """User facing processing controls."""

    noise_reduction: float = 0.6
    clarity: float = 0.6
    auto_gain: bool = True

    def clamped(self) -> "ProcessorParams":
        return ProcessorParams(
            noise_reduction=float(np.clip(self.noise_reduction, 0.0, 1.0)),
            clarity=float(np.clip(self.clarity, 0.0, 1.0)),
            auto_gain=bool(self.auto_gain),
        )


def soft_clip(x: np.ndarray, threshold: float = 0.80, ceiling: float = 0.98) -> np.ndarray:
    """Smoothly limit peaks below full scale, without hard clipping."""
    ax = np.abs(x)
    over = ax > threshold
    if not np.any(over):
        return x
    y = x.copy()
    span = ceiling - threshold
    y[over] = np.sign(x[over]) * (
        threshold + span * np.tanh((ax[over] - threshold) / span)
    )
    return y


class NoiseSuppressor:
    """STFT spectral subtraction with a percentile based noise profile.

    The noise floor per frequency bin is estimated from the 20th percentile of
    the last ~1.5 seconds of the smoothed power spectrum.  This is far more
    robust than a plain minimum tracker while remaining cheap enough to run in
    real time.
    """

    def __init__(self, sample_rate: int) -> None:
        self.sample_rate = sample_rate
        self.frame_size = 1024 if sample_rate >= 32000 else 512
        self.hop = self.frame_size // 4
        self.bins = self.frame_size // 2 + 1

        # Periodic Hann window. With 75% overlap the squared windows sum to
        # 1.5, which normalises the weighted overlap-add reconstruction.
        n = np.arange(self.frame_size, dtype=np.float64)
        self.window = (0.5 - 0.5 * np.cos(2.0 * np.pi * n / self.frame_size)).astype(
            np.float32
        )
        self.ola_norm = float(np.sum(self.window**2) / self.hop)

        self.strength = 0.6
        self._pending = np.zeros(0, dtype=np.float32)
        self._in_frame = np.zeros(self.frame_size, dtype=np.float32)
        self._out_acc = np.zeros(self.frame_size, dtype=np.float32)
        self._out_ready = np.zeros(0, dtype=np.float32)

        self._history_frames = max(24, int(1.5 * sample_rate / self.hop))
        self._history = np.zeros((self._history_frames, self.bins), dtype=np.float32)
        self._history_count = 0
        self._history_index = 0
        self._frame_count = 0
        self._smoothed_power: np.ndarray | None = None
        self._noise_psd: np.ndarray | None = None

        self._gain_prev = np.ones(self.bins, dtype=np.float32)

    @property
    def latency_samples(self) -> int:
        return self.frame_size

    def reset(self) -> None:
        self._pending = np.zeros(0, dtype=np.float32)
        self._in_frame.fill(0.0)
        self._out_acc.fill(0.0)
        self._out_ready = np.zeros(0, dtype=np.float32)
        self._history.fill(0.0)
        self._history_count = 0
        self._history_index = 0
        self._frame_count = 0
        self._smoothed_power = None
        self._noise_psd = None
        self._gain_prev.fill(1.0)

    def process(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float32).reshape(-1)
        n = x.shape[0]
        if n == 0:
            return x

        self._pending = np.concatenate((self._pending, x))
        produced: list[np.ndarray] = []
        pos = 0
        hop = self.hop

        while self._pending.shape[0] - pos >= hop:
            block = self._pending[pos : pos + hop]
            pos += hop

            self._in_frame[:-hop] = self._in_frame[hop:]
            self._in_frame[-hop:] = block

            spectrum = np.fft.rfft(self._in_frame * self.window)
            power = (
                spectrum.real * spectrum.real + spectrum.imag * spectrum.imag
            ).astype(np.float32)

            gain = self._compute_gain(power)
            spectrum *= gain
            frame = np.fft.irfft(spectrum, n=self.frame_size).astype(np.float32)
            frame *= self.window

            self._out_acc += frame
            produced.append((self._out_acc[:hop] / self.ola_norm).copy())
            self._out_acc[:-hop] = self._out_acc[hop:]
            self._out_acc[-hop:] = 0.0

        if pos:
            self._pending = self._pending[pos:]
        if produced:
            new = np.concatenate(produced)
            self._out_ready = (
                new if self._out_ready.size == 0 else np.concatenate((self._out_ready, new))
            )

        if self._out_ready.size >= n:
            out = self._out_ready[:n].copy()
            self._out_ready = self._out_ready[n:]
            return out

        # The filter is causal: at startup it needs one frame worth of input
        # before it can emit audio. Pad with silence to keep block alignment.
        out = np.zeros(n, dtype=np.float32)
        have = self._out_ready.size
        out[:have] = self._out_ready
        self._out_ready = np.zeros(0, dtype=np.float32)
        return out

    # ------------------------------------------------------------------ #
    # Noise profile and spectral gain
    # ------------------------------------------------------------------ #
    def _compute_gain(self, power: np.ndarray) -> np.ndarray:
        self._update_noise_profile(power)

        strength = float(np.clip(self.strength, 0.0, 1.0))
        if strength <= 1e-3 or self._noise_psd is None:
            self._gain_prev.fill(1.0)
            return self._gain_prev

        snr = power / np.maximum(self._noise_psd, 1e-12)
        over_subtraction = 1.0 + 2.2 * strength
        gain = 1.0 - over_subtraction / np.maximum(snr, 1e-6)

        floor_db = -6.0 - 20.0 * strength
        floor = 10.0 ** (floor_db / 20.0)
        gain = np.clip(gain, floor, 1.0).astype(np.float32)

        # Smooth across neighbouring bins to avoid "musical noise".
        smoothed = np.empty_like(gain)
        smoothed[0] = 0.75 * gain[0] + 0.25 * gain[1]
        smoothed[-1] = 0.25 * gain[-2] + 0.75 * gain[-1]
        if gain.size > 2:
            smoothed[1:-1] = (
                0.25 * gain[:-2] + 0.5 * gain[1:-1] + 0.25 * gain[2:]
            )
        gain = smoothed

        # Smooth over time, opening faster than it closes.
        prev = self._gain_prev
        alpha = np.where(gain < prev, 0.45, 0.78).astype(np.float32)
        gain = alpha * prev + (1.0 - alpha) * gain
        self._gain_prev = gain
        return gain

    def _update_noise_profile(self, power: np.ndarray) -> None:
        if self._smoothed_power is None:
            self._smoothed_power = power.copy()
        else:
            self._smoothed_power = (
                0.80 * self._smoothed_power + 0.20 * power
            ).astype(np.float32)

        if self._history_count == 0:
            self._history[:] = self._smoothed_power
            self._history_count = 1
            self._history_index = 1 % self._history_frames
            self._noise_psd = self._smoothed_power.copy()
        else:
            self._history[self._history_index] = self._smoothed_power
            self._history_index = (self._history_index + 1) % self._history_frames
            if self._history_count < self._history_frames:
                self._history_count += 1

            # Recompute the percentile only every few frames: the noise floor
            # moves slowly and this keeps the CPU cost low.
            if self._frame_count % 16 == 0:
                window = self._history[: self._history_count]
                if self._history_count >= 8:
                    estimate = np.percentile(window, 20.0, axis=0)
                else:
                    estimate = np.mean(window, axis=0)
                self._noise_psd = np.maximum(
                    estimate.astype(np.float32) * 1.4, 1e-12
                )

        self._frame_count += 1


class VoiceEQ:
    """High-pass plus speech presence shaping, controlled by ``clarity``.

    All sections run as one SOS cascade, which is both faster and numerically
    stable compared with chaining individual biquads.
    """

    def __init__(self, sample_rate: int) -> None:
        self.sample_rate = sample_rate
        self._highpass = butter(2, 75.0, btype="highpass", fs=sample_rate, output="sos")
        self._sos = np.vstack(
            [
                self._highpass,
                np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]]),
                np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]]),
                np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]]),
            ]
        )
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)
        self._clarity = -1.0

    @staticmethod
    def _as_sos(b: np.ndarray, a: np.ndarray) -> np.ndarray:
        return np.array([[b[0], b[1], b[2], 1.0, a[1], a[2]]])

    def set_clarity(self, clarity: float) -> None:
        clarity = float(np.clip(clarity, 0.0, 1.0))
        if abs(clarity - self._clarity) < 0.005:
            return
        self._clarity = clarity
        low = self._as_sos(
            *low_shelf(self.sample_rate, 260.0, -2.5 * clarity)
        )
        presence = self._as_sos(
            *peaking_eq(self.sample_rate, 2400.0, 0.9, 4.5 * clarity)
        )
        air = self._as_sos(
            *high_shelf(self.sample_rate, 6500.0, 2.5 * clarity)
        )
        self._sos = np.vstack([self._highpass, low, presence, air])

    def process(self, x: np.ndarray) -> np.ndarray:
        y, self._zi = sosfilt(self._sos, x, zi=self._zi)
        return y.astype(np.float32)

    def reset(self) -> None:
        self._zi.fill(0.0)


class Compressor:
    """Feed-forward compressor with a soft ratio and gentle make-up gain.

    The envelope and gain are updated every ``control_step`` samples (0.33 ms
    at 48 kHz) and held for that short interval.  This keeps the sound smooth
    while avoiding a per-sample Python loop.
    """

    def __init__(
        self,
        sample_rate: int,
        threshold_db: float = -26.0,
        ratio: float = 2.5,
        attack_ms: float = 6.0,
        release_ms: float = 140.0,
        makeup_db: float = 3.0,
        control_step: int = 16,
    ) -> None:
        self.control_step = max(1, int(control_step))
        dt = self.control_step / float(sample_rate)
        self.env = 0.0
        self.attack = float(np.exp(-dt / (attack_ms / 1000.0)))
        self.release = float(np.exp(-dt / (release_ms / 1000.0)))
        self.threshold = float(10.0 ** (threshold_db / 20.0))
        self.slope = 1.0 / ratio - 1.0
        self.makeup = float(10.0 ** (makeup_db / 20.0))

    def process(self, x: np.ndarray) -> np.ndarray:
        n = x.size
        if n == 0:
            return x

        step = self.control_step
        count = (n + step - 1) // step
        gains = np.empty(count, dtype=np.float32)
        env = self.env
        attack, release = self.attack, self.release
        threshold, slope = self.threshold, self.slope

        for index in range(count):
            chunk = x[index * step : (index + 1) * step]
            level = float(np.max(np.abs(chunk)))
            if level > env:
                env = attack * env + (1.0 - attack) * level
            else:
                env = release * env + (1.0 - release) * level

            if env > threshold:
                gains[index] = (env / threshold) ** slope
            else:
                gains[index] = 1.0

        self.env = env
        gain = np.repeat(gains, step)[:n]
        return (x * gain * self.makeup).astype(np.float32, copy=False)

    def reset(self) -> None:
        self.env = 0.0


class AutoGain:
    """Slow RMS leveller that keeps speech at a comfortable level."""

    def __init__(
        self,
        sample_rate: int,
        target_db: float = -20.0,
        max_gain_db: float = 12.0,
        min_gain_db: float = -9.0,
        time_constant_s: float = 0.6,
    ) -> None:
        self.sample_rate = sample_rate
        self.target_rms = float(10.0 ** (target_db / 20.0))
        self.max_gain = float(10.0 ** (max_gain_db / 20.0))
        self.min_gain = float(10.0 ** (min_gain_db / 20.0))
        self.time_constant = time_constant_s
        self.gain = 1.0

    def process(self, x: np.ndarray) -> np.ndarray:
        n = x.shape[0]
        if n == 0:
            return x

        rms = float(np.sqrt(np.mean(np.square(x, dtype=np.float64)) + 1e-12))
        desired = 1.0
        if rms > 1e-4:  # ~ -80 dBFS: do not amplify silence
            desired = self.target_rms / rms
        desired = float(np.clip(desired, self.min_gain, self.max_gain))

        dt = n / self.sample_rate
        alpha = 1.0 - float(np.exp(-dt / max(self.time_constant, 1e-3)))
        target = self.gain + (desired - self.gain) * alpha
        ramp = np.linspace(self.gain, target, n, dtype=np.float32)
        self.gain = target
        return (x * ramp).astype(np.float32)

    def reset(self) -> None:
        self.gain = 1.0


class AudioProcessor:
    """Full streaming speech enhancement chain."""

    def __init__(self, sample_rate: int, params: ProcessorParams | None = None) -> None:
        self.sample_rate = sample_rate
        self.params = (params or ProcessorParams()).clamped()
        self.noise_suppressor = NoiseSuppressor(sample_rate)
        self.eq = VoiceEQ(sample_rate)
        self.compressor = Compressor(sample_rate)
        self.auto_gain = AutoGain(sample_rate)
        self._apply_params()

    @property
    def latency_samples(self) -> int:
        return self.noise_suppressor.latency_samples

    def set_params(self, params: ProcessorParams) -> None:
        self.params = params.clamped()
        self._apply_params()

    def set_controls(
        self,
        noise_reduction: float | None = None,
        clarity: float | None = None,
        auto_gain: bool | None = None,
    ) -> None:
        self.params = replace(
            self.params,
            **{
                key: value
                for key, value in {
                    "noise_reduction": noise_reduction,
                    "clarity": clarity,
                    "auto_gain": auto_gain,
                }.items()
                if value is not None
            },
        ).clamped()
        self._apply_params()

    def _apply_params(self) -> None:
        self.noise_suppressor.strength = self.params.noise_reduction
        self.eq.set_clarity(self.params.clarity)

    def reset(self) -> None:
        self.noise_suppressor.reset()
        self.eq.reset()
        self.compressor.reset()
        self.auto_gain.reset()

    def process(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float32).reshape(-1)
        if x.shape[0] == 0:
            return x

        params = self.params
        self.noise_suppressor.strength = params.noise_reduction

        y = self.noise_suppressor.process(x)
        y = self.eq.process(y)
        y = self.compressor.process(y)
        if params.auto_gain:
            y = self.auto_gain.process(y)
        else:
            self.auto_gain.reset()
        y = soft_clip(y)
        return y.astype(np.float32, copy=False)
