"""Unit tests for the ClearHear DSP and buffering primitives."""

from __future__ import annotations

import unittest

import numpy as np

from clearhear.audio.engine import RingBuffer, StreamingResampler
from clearhear.dsp import AudioProcessor, ProcessorParams
from clearhear.dsp.processor import NoiseSuppressor, soft_clip


def _run_in_blocks(processor: AudioProcessor, x: np.ndarray, block: int = 480) -> np.ndarray:
    chunks = [processor.process(x[i : i + block]) for i in range(0, x.size, block)]
    return np.concatenate(chunks)


class ProcessorTests(unittest.TestCase):
    sample_rate = 48000

    def test_output_length_and_finiteness(self) -> None:
        rng = np.random.default_rng(1)
        x = rng.normal(0, 0.1, 12345).astype(np.float32)
        processor = AudioProcessor(self.sample_rate)

        outputs = []
        position = 0
        for size in (1, 7, 256, 100, 999, 512, 4096):
            block = x[position : position + size]
            position += size
            if block.size:
                outputs.append(processor.process(block))
        outputs.append(processor.process(x[position:]))
        y = np.concatenate(outputs)

        self.assertEqual(y.shape, x.shape)
        self.assertTrue(np.isfinite(y).all())

    def test_stft_reconstruction_when_noise_reduction_is_off(self) -> None:
        sample_rate = self.sample_rate
        t = np.arange(sample_rate * 2) / sample_rate
        x = (
            0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 1200 * t)
        ).astype(np.float32)

        suppressor = NoiseSuppressor(sample_rate)
        suppressor.strength = 0.0
        y = np.concatenate(
            [suppressor.process(x[i : i + 480]) for i in range(0, x.size, 480)]
        )

        best_lag, best_error = 0, float("inf")
        for lag in range(0, 2000):
            aligned = y[lag : lag + 20000]
            if aligned.size < 20000:
                break
            error = float(np.sqrt(np.mean((aligned - x[:20000]) ** 2)))
            if error < best_error:
                best_lag, best_error = lag, error

        self.assertLess(best_lag, suppressor.frame_size + suppressor.hop)
        self.assertLess(best_error, 1e-4)

    def test_noise_is_reduced(self) -> None:
        rng = np.random.default_rng(7)
        x = rng.normal(0, 0.05, self.sample_rate * 4).astype(np.float32)

        results = {}
        for strength in (0.0, 0.8):
            processor = AudioProcessor(
                self.sample_rate,
                ProcessorParams(
                    noise_reduction=strength, clarity=0.0, auto_gain=False
                ),
            )
            results[strength] = _run_in_blocks(processor, x)

        segment = slice(self.sample_rate * 2, self.sample_rate * 3)
        before = float(np.sqrt(np.mean(x[segment] ** 2)))
        after = float(np.sqrt(np.mean(results[0.8][segment] ** 2)))
        reduction_db = 20 * np.log10(before / max(after, 1e-9))
        self.assertGreater(reduction_db, 6.0)

    def test_speech_energy_survives(self) -> None:
        rng = np.random.default_rng(11)
        sample_rate = self.sample_rate
        t = np.arange(sample_rate * 4) / sample_rate
        speech = sum(
            (0.10 / k) * np.sin(2 * np.pi * 150 * k * t + k) for k in range(1, 10)
        )
        gate = (np.sin(2 * np.pi * 1.2 * t) > -0.2).astype(float)
        speech = (speech * gate).astype(np.float32)
        x = (speech + rng.normal(0, 0.02, t.size)).astype(np.float32)

        processor = AudioProcessor(
            sample_rate,
            ProcessorParams(noise_reduction=0.8, clarity=0.5, auto_gain=False),
        )
        y = _run_in_blocks(processor, x)

        # Look at the loudest 10% of the input: speech must not be gated away.
        threshold = np.percentile(np.abs(x), 90)
        loud = np.abs(x) >= threshold
        ratio = np.sqrt(np.mean(y[loud] ** 2)) / max(
            np.sqrt(np.mean(x[loud] ** 2)), 1e-9
        )
        self.assertGreater(ratio, 0.3)
        self.assertLessEqual(float(np.max(np.abs(y))), 1.0)

    def test_limiter_bounds_output(self) -> None:
        sample_rate = self.sample_rate
        t = np.arange(sample_rate) / sample_rate
        x = (5.0 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
        processor = AudioProcessor(
            sample_rate,
            ProcessorParams(noise_reduction=0.0, clarity=0.0, auto_gain=False),
        )
        y = _run_in_blocks(processor, x)
        self.assertLess(float(np.max(np.abs(y))), 1.0)

    def test_soft_clip_is_bounded_and_odd(self) -> None:
        x = np.array([-10.0, -0.5, 0.0, 0.5, 10.0], dtype=np.float32)
        y = soft_clip(x)
        self.assertLess(float(np.max(np.abs(y))), 1.0)
        np.testing.assert_allclose(y, -soft_clip(-x), atol=1e-7)


class BufferTests(unittest.TestCase):
    def test_ring_buffer_basic(self) -> None:
        ring = RingBuffer(10)
        ring.write(np.arange(8, dtype=np.float32))
        np.testing.assert_array_equal(ring.read(3), [0, 1, 2])
        ring.write(np.arange(8, 12, dtype=np.float32))
        np.testing.assert_array_equal(ring.read(9), [3, 4, 5, 6, 7, 8, 9, 10, 11])

    def test_ring_buffer_overrun_drops_oldest(self) -> None:
        ring = RingBuffer(10)
        ring.write(np.arange(10, dtype=np.float32))
        ring.write(np.arange(10, 20, dtype=np.float32))
        np.testing.assert_array_equal(
            ring.read(10), [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
        )

    def test_ring_buffer_underrun_pads_silence(self) -> None:
        ring = RingBuffer(10)
        ring.write(np.array([1.0, 2.0, 3.0], dtype=np.float32))
        np.testing.assert_array_equal(ring.read(5), [1, 2, 3, 0, 0])

    def test_resampler_identity(self) -> None:
        rng = np.random.default_rng(3)
        x = rng.normal(0, 0.1, 480).astype(np.float32)
        resampler = StreamingResampler(48000, 48000)
        y = resampler.process(x)
        np.testing.assert_allclose(y, x, atol=1e-6)

    def test_resampler_44100_to_48000(self) -> None:
        resampler = StreamingResampler(44100, 48000)
        block = np.sin(np.arange(441, dtype=np.float32) * 0.1)
        total = 0
        for _ in range(100):
            total += resampler.process(block).size
        expected = 44100 * (48000 / 44100)
        self.assertAlmostEqual(total, expected, delta=5)


if __name__ == "__main__":
    unittest.main()
