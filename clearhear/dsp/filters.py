"""Small, stateful filter primitives used by the audio processor.

Everything here is streaming friendly: filter state is kept between calls so
that the audio can be processed block by block without clicks.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, lfilter, sosfilt


class Biquad:
    """A direct-form II transposed biquad with persistent state."""

    def __init__(self, b: np.ndarray, a: np.ndarray) -> None:
        self.b = np.asarray(b, dtype=np.float64)
        self.a = np.asarray(a, dtype=np.float64)
        self.zi = np.zeros(max(len(self.a), len(self.b)) - 1, dtype=np.float64)

    def set_coefficients(self, b: np.ndarray, a: np.ndarray) -> None:
        """Update coefficients while keeping the current filter state."""
        new_b = np.asarray(b, dtype=np.float64)
        new_a = np.asarray(a, dtype=np.float64)
        if new_b.shape != self.b.shape or new_a.shape != self.a.shape:
            self.zi = np.zeros(max(len(new_a), len(new_b)) - 1, dtype=np.float64)
        self.b = new_b
        self.a = new_a

    def process(self, x: np.ndarray) -> np.ndarray:
        y, self.zi = lfilter(self.b, self.a, x, zi=self.zi)
        return y

    def reset(self) -> None:
        self.zi.fill(0.0)


class SOSFilter:
    """Second-order-sections filter (stable for high-order Butterworth)."""

    def __init__(self, sos: np.ndarray) -> None:
        self.sos = np.asarray(sos, dtype=np.float64)
        self.zi = np.zeros((self.sos.shape[0], 2), dtype=np.float64)

    def process(self, x: np.ndarray) -> np.ndarray:
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y

    def reset(self) -> None:
        self.zi.fill(0.0)


def highpass(sample_rate: int, cutoff_hz: float, order: int = 2) -> SOSFilter:
    """Butterworth high-pass filter."""
    cutoff_hz = max(20.0, min(cutoff_hz, sample_rate / 2.0 - 100.0))
    sos = butter(order, cutoff_hz, btype="highpass", fs=sample_rate, output="sos")
    return SOSFilter(sos)


def peaking_eq(sample_rate: int, freq_hz: float, q: float, gain_db: float):
    """RBJ audio-EQ-cookbook peaking equaliser coefficients."""
    if abs(gain_db) < 1e-6:
        return np.array([1.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])

    freq_hz = min(max(freq_hz, 20.0), sample_rate / 2.0 - 50.0)
    amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * freq_hz / sample_rate
    alpha = np.sin(w0) / (2.0 * q)
    cos_w0 = np.cos(w0)

    b = np.array([1.0 + alpha * amp, -2.0 * cos_w0, 1.0 - alpha * amp])
    a = np.array([1.0 + alpha / amp, -2.0 * cos_w0, 1.0 - alpha / amp])
    return b / a[0], a / a[0]


def low_shelf(sample_rate: int, freq_hz: float, gain_db: float, shelf_slope: float = 0.8):
    """RBJ low-shelf equaliser coefficients."""
    if abs(gain_db) < 1e-6:
        return np.array([1.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])

    freq_hz = min(max(freq_hz, 20.0), sample_rate / 2.0 - 50.0)
    amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * freq_hz / sample_rate
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    alpha = sin_w0 / 2.0 * np.sqrt((amp + 1.0 / amp) * (1.0 / shelf_slope - 1.0) + 2.0)
    beta = 2.0 * np.sqrt(amp) * alpha

    b = np.array(
        [
            amp * ((amp + 1.0) - (amp - 1.0) * cos_w0 + beta),
            2.0 * amp * ((amp - 1.0) - (amp + 1.0) * cos_w0),
            amp * ((amp + 1.0) - (amp - 1.0) * cos_w0 - beta),
        ]
    )
    a = np.array(
        [
            (amp + 1.0) + (amp - 1.0) * cos_w0 + beta,
            -2.0 * ((amp - 1.0) + (amp + 1.0) * cos_w0),
            (amp + 1.0) + (amp - 1.0) * cos_w0 - beta,
        ]
    )
    return b / a[0], a / a[0]


def high_shelf(sample_rate: int, freq_hz: float, gain_db: float, shelf_slope: float = 0.8):
    """RBJ high-shelf equaliser coefficients."""
    if abs(gain_db) < 1e-6:
        return np.array([1.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])

    freq_hz = min(max(freq_hz, 20.0), sample_rate / 2.0 - 50.0)
    amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * freq_hz / sample_rate
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    alpha = sin_w0 / 2.0 * np.sqrt((amp + 1.0 / amp) * (1.0 / shelf_slope - 1.0) + 2.0)
    beta = 2.0 * np.sqrt(amp) * alpha

    b = np.array(
        [
            amp * ((amp + 1.0) + (amp - 1.0) * cos_w0 + beta),
            -2.0 * amp * ((amp - 1.0) + (amp + 1.0) * cos_w0),
            amp * ((amp + 1.0) + (amp - 1.0) * cos_w0 - beta),
        ]
    )
    a = np.array(
        [
            (amp + 1.0) - (amp - 1.0) * cos_w0 + beta,
            2.0 * ((amp - 1.0) - (amp + 1.0) * cos_w0),
            (amp + 1.0) - (amp - 1.0) * cos_w0 - beta,
        ]
    )
    return b / a[0], a / a[0]
