"""Real-time capture -> processing -> playback engine.

Architecture
------------
``sounddevice.InputStream`` -> bounded queue -> processing thread
    -> ``AudioProcessor`` -> adaptive resampler -> ring buffer
    -> ``sounddevice.OutputStream``

The two audio devices are opened independently, so the microphone and the
headphones may use different sample rates.  A tiny adaptive ratio on the
resampler compensates for clock drift between the two devices.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, replace
from typing import Callable

import numpy as np
import sounddevice as sd

from ..dsp import AudioProcessor


class AudioEngineError(RuntimeError):
    """User-presentable audio engine failure."""


@dataclass(frozen=True)
class EngineSettings:
    input_device: int
    output_device: int
    noise_reduction: float = 0.6
    clarity: float = 0.6
    auto_gain: bool = True
    volume: float = 0.85
    input_gain_db: float = 0.0
    buffer_ms: int = 120


class RingBuffer:
    """Single-producer / single-consumer float ring buffer."""

    def __init__(self, capacity: int) -> None:
        self._capacity = max(1, int(capacity))
        self._data = np.zeros(self._capacity, dtype=np.float32)
        self._read = 0
        self._write = 0
        self._size = 0
        self._lock = threading.Lock()

    @property
    def size(self) -> int:
        with self._lock:
            return self._size

    @property
    def capacity(self) -> int:
        return self._capacity

    def write(self, samples: np.ndarray) -> None:
        samples = np.asarray(samples, dtype=np.float32).reshape(-1)
        n = samples.size
        if n == 0:
            return
        with self._lock:
            if n >= self._capacity:
                self._data[:] = samples[-self._capacity :]
                self._read = 0
                self._write = 0
                self._size = self._capacity
                return

            free = self._capacity - self._size
            if n > free:
                drop = n - free
                self._read = (self._read + drop) % self._capacity
                self._size -= drop

            first = min(n, self._capacity - self._write)
            self._data[self._write : self._write + first] = samples[:first]
            remaining = n - first
            if remaining:
                self._data[:remaining] = samples[first:]
            self._write = (self._write + n) % self._capacity
            self._size += n

    def read(self, count: int) -> np.ndarray:
        out = np.zeros(int(count), dtype=np.float32)
        with self._lock:
            take = min(out.size, self._size)
            if take:
                first = min(take, self._capacity - self._read)
                out[:first] = self._data[self._read : self._read + first]
                remaining = take - first
                if remaining:
                    out[first:take] = self._data[:remaining]
                self._read = (self._read + take) % self._capacity
                self._size -= take
        return out


class StreamingResampler:
    """Linear interpolator that works on arbitrary block sizes.

    Linear interpolation is transparent for 1:1 streams and is perfectly
    adequate for converting the usual 44.1/48/16 kHz device rates.  The
    ``ratio`` argument lets the engine nudge the rate slightly to keep the
    playback buffer at its target fill level.
    """

    def __init__(self, input_rate: int, output_rate: int) -> None:
        self.base_step = float(input_rate) / float(output_rate)
        self._position = 0.0
        self._buffer = np.zeros(0, dtype=np.float32)

    def process(self, samples: np.ndarray, ratio: float = 1.0) -> np.ndarray:
        samples = np.asarray(samples, dtype=np.float32).reshape(-1)
        if samples.size:
            self._buffer = np.concatenate((self._buffer, samples))

        if self._buffer.size < 2:
            return np.zeros(0, dtype=np.float32)

        step = self.base_step * float(ratio)
        if step <= 0.0:
            return np.zeros(0, dtype=np.float32)

        available = self._buffer.size - 1 - self._position
        if available < 0.0:
            return np.zeros(0, dtype=np.float32)

        count = int(np.floor(available / step)) + 1
        if count <= 0:
            return np.zeros(0, dtype=np.float32)

        indices = self._position + step * np.arange(count, dtype=np.float64)
        out = np.interp(
            indices,
            np.arange(self._buffer.size, dtype=np.float64),
            self._buffer,
        ).astype(np.float32)

        self._position = indices[-1] + step
        consumed = int(np.floor(self._position))
        if consumed:
            self._buffer = self._buffer[consumed:].copy()
            self._position -= consumed
        return out

    def reset(self) -> None:
        self._position = 0.0
        self._buffer = np.zeros(0, dtype=np.float32)


class AudioEngine:
    """Owns the audio streams and the processing thread."""

    def __init__(self) -> None:
        self.on_level: Callable[[float, float], None] = lambda input_db, output_db: None
        self.on_error: Callable[[str], None] = lambda message: None
        self.on_state: Callable[[str], None] = lambda state: None
        self.on_stats: Callable[[float, int, int], None] = (
            lambda latency_s, xruns, sample_rate: None
        )

        self._lifecycle = threading.Lock()
        self._running = threading.Event()
        self._stop_event = threading.Event()
        self._param_lock = threading.Lock()

        self._settings: EngineSettings | None = None
        self._processor: AudioProcessor | None = None
        self._resampler: StreamingResampler | None = None
        self._ring: RingBuffer | None = None
        self._in_queue: queue.Queue[np.ndarray] | None = None
        self._thread: threading.Thread | None = None

        self._in_stream: sd.InputStream | None = None
        self._out_stream: sd.OutputStream | None = None
        self._in_rate = 48000
        self._out_rate = 48000
        self._out_channels = 2
        self._target_fill = 0
        self._ratio = 1.0
        self._in_gain_current = 1.0
        self._volume_current = 1.0
        self._xruns = 0
        self._last_level_time = 0.0
        self._last_stats_time = 0.0

        # Processing parameters are read on the audio thread and updated from
        # the UI thread.  A separate lock keeps the snapshot consistent.
        self._noise_reduction = 0.6
        self._clarity = 0.6
        self._auto_gain = True
        self._volume = 0.85
        self._input_gain_db = 0.0

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    @property
    def is_running(self) -> bool:
        return self._running.is_set()

    @property
    def sample_rate(self) -> int:
        return self._in_rate

    def start(self, settings: EngineSettings) -> None:
        with self._lifecycle:
            if self._running.is_set():
                return

            settings = replace(
                settings,
                noise_reduction=float(np.clip(settings.noise_reduction, 0.0, 1.0)),
                clarity=float(np.clip(settings.clarity, 0.0, 1.0)),
                volume=float(np.clip(settings.volume, 0.0, 1.5)),
                input_gain_db=float(np.clip(settings.input_gain_db, -24.0, 36.0)),
                buffer_ms=int(np.clip(settings.buffer_ms, 50, 400)),
            )
            self._settings = settings
            self._stop_event.clear()
            self._xruns = 0
            self._ratio = 1.0
            self._in_gain_current = float(10.0 ** (settings.input_gain_db / 20.0))
            self._volume_current = settings.volume
            self._noise_reduction = settings.noise_reduction
            self._clarity = settings.clarity
            self._auto_gain = settings.auto_gain
            self._volume = settings.volume
            self._input_gain_db = settings.input_gain_db

            out_stream = None
            in_stream = None
            try:
                out_stream, self._out_rate, self._out_channels = self._open_output(
                    settings.output_device
                )
                in_stream, self._in_rate, _ = self._open_input(settings.input_device)
            except Exception:
                if out_stream is not None:
                    self._safe_close(out_stream)
                raise

            self._processor = AudioProcessor(
                self._in_rate,
                params=None,
            )
            self._processor.set_controls(
                self._noise_reduction, self._clarity, self._auto_gain
            )
            self._resampler = StreamingResampler(self._in_rate, self._out_rate)
            self._ring = RingBuffer(int(self._out_rate * 1.0))
            self._target_fill = max(
                1, int(self._out_rate * settings.buffer_ms / 1000.0)
            )
            self._in_queue = queue.Queue(maxsize=48)

            self._in_stream = in_stream
            self._out_stream = out_stream

            try:
                out_stream.start()
                in_stream.start()
            except Exception as exc:
                self._safe_close(out_stream)
                self._safe_close(in_stream)
                self._in_stream = None
                self._out_stream = None
                raise AudioEngineError(self._friendly_error(exc)) from exc

            self._running.set()
            self._thread = threading.Thread(
                target=self._processing_loop, name="ClearHearProcessor", daemon=True
            )
            self._thread.start()
            self._emit_state("running")

    def stop(self) -> None:
        with self._lifecycle:
            self._stop_event.set()

            in_stream, out_stream = self._in_stream, self._out_stream
            self._in_stream = None
            self._out_stream = None
            self._running.clear()

            if in_stream is not None:
                self._safe_close(in_stream)
            if out_stream is not None:
                self._safe_close(out_stream)

            thread = self._thread
            self._thread = None
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=1.5)

            self._in_queue = None
            self._ring = None
            self._resampler = None
            self._processor = None
            self._emit_state("stopped")

    def update_controls(
        self,
        *,
        noise_reduction: float | None = None,
        clarity: float | None = None,
        auto_gain: bool | None = None,
        volume: float | None = None,
        input_gain_db: float | None = None,
    ) -> None:
        with self._param_lock:
            if noise_reduction is not None:
                self._noise_reduction = float(np.clip(noise_reduction, 0.0, 1.0))
            if clarity is not None:
                self._clarity = float(np.clip(clarity, 0.0, 1.0))
            if auto_gain is not None:
                self._auto_gain = bool(auto_gain)
            if volume is not None:
                self._volume = float(np.clip(volume, 0.0, 1.5))
            if input_gain_db is not None:
                self._input_gain_db = float(np.clip(input_gain_db, -24.0, 36.0))
            settings = self._settings
            if settings is not None:
                self._settings = replace(
                    settings,
                    noise_reduction=self._noise_reduction,
                    clarity=self._clarity,
                    auto_gain=self._auto_gain,
                    volume=self._volume,
                    input_gain_db=self._input_gain_db,
                )

        processor = self._processor
        if processor is not None:
            processor.set_controls(
                noise_reduction=self._noise_reduction,
                clarity=self._clarity,
                auto_gain=self._auto_gain,
            )

    # ------------------------------------------------------------------ #
    # Stream helpers
    # ------------------------------------------------------------------ #
    def _open_output(self, device_index: int):
        try:
            info = sd.query_devices(device_index)
        except Exception as exc:
            raise AudioEngineError(f"Invalid output device: {exc}") from exc
        if int(info["max_output_channels"]) <= 0:
            raise AudioEngineError("The selected output device has no output channels.")

        channels = min(2, int(info["max_output_channels"]))
        errors: list[str] = []
        for rate in self._rate_candidates(info):
            try:
                stream = sd.OutputStream(
                    device=device_index,
                    channels=channels,
                    samplerate=rate,
                    dtype="float32",
                    blocksize=0,
                    latency="low",
                    callback=self._output_callback,
                )
                return stream, rate, channels
            except Exception as exc:
                errors.append(f"{rate} Hz: {exc}")

        raise AudioEngineError(
            "Could not open the output device.\n\n"
            + "\n".join(errors[-3:])
            + "\n\nTry another output device or close applications using it."
        )

    def _open_input(self, device_index: int):
        try:
            info = sd.query_devices(device_index)
        except Exception as exc:
            raise AudioEngineError(f"Invalid input device: {exc}") from exc
        if int(info["max_input_channels"]) <= 0:
            raise AudioEngineError("The selected microphone has no input channels.")

        errors: list[str] = []
        for rate in self._rate_candidates(info):
            try:
                stream = sd.InputStream(
                    device=device_index,
                    channels=1,
                    samplerate=rate,
                    dtype="float32",
                    blocksize=0,
                    latency="low",
                    callback=self._input_callback,
                )
                return stream, rate, 1
            except Exception as exc:
                errors.append(f"{rate} Hz: {exc}")

        raise AudioEngineError(
            "Could not open the microphone.\n\n"
            + "\n".join(errors[-3:])
            + "\n\nCheck Windows microphone permissions or try another device."
        )

    @staticmethod
    def _rate_candidates(info: dict) -> list[int]:
        preferred = int(round(float(info.get("default_samplerate", 48000))))
        candidates: list[int] = []
        for rate in (preferred, 48000, 44100, 32000, 16000):
            rate = int(rate)
            if rate > 0 and rate not in candidates:
                candidates.append(rate)
        return candidates

    @staticmethod
    def _friendly_error(exc: Exception) -> str:
        text = str(exc).strip() or exc.__class__.__name__
        return f"Audio could not start: {text}"

    @staticmethod
    def _safe_close(stream) -> None:
        try:
            stream.stop()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # Callbacks (real-time audio threads)
    # ------------------------------------------------------------------ #
    def _input_callback(self, indata, frames, time_info, status) -> None:
        if status:
            self._xruns += 1
        queue_ref = self._in_queue
        if queue_ref is None:
            return
        block = indata[:, 0].copy()
        try:
            queue_ref.put_nowait(block)
        except queue.Full:
            # Keep the newest audio: drop one old block and retry.
            try:
                queue_ref.get_nowait()
            except queue.Empty:
                pass
            try:
                queue_ref.put_nowait(block)
            except queue.Full:
                pass

    def _output_callback(self, outdata, frames, time_info, status) -> None:
        if status:
            self._xruns += 1
        ring = self._ring
        if ring is None:
            outdata.fill(0.0)
            return
        data = ring.read(frames)
        channels = outdata.shape[1]
        outdata[:, 0] = data
        for channel in range(1, channels):
            outdata[:, channel] = data

    # ------------------------------------------------------------------ #
    # Processing thread
    # ------------------------------------------------------------------ #
    def _processing_loop(self) -> None:
        while not self._stop_event.is_set():
            queue_ref = self._in_queue
            if queue_ref is None:
                break
            try:
                block = queue_ref.get(timeout=0.1)
            except queue.Empty:
                continue

            try:
                self._process_block(block)
            except Exception as exc:  # keep the UI informed instead of dying
                self._emit_error(f"Audio processing stopped: {exc}")
                self._stop_event.set()
                break

        if not self._stop_event.is_set():
            self._stop_event.set()

    def _process_block(self, block: np.ndarray) -> None:
        processor = self._processor
        resampler = self._resampler
        ring = self._ring
        if processor is None or resampler is None or ring is None:
            return

        with self._param_lock:
            noise_reduction = self._noise_reduction
            clarity = self._clarity
            auto_gain = self._auto_gain
            volume = self._volume
            input_gain_db = self._input_gain_db

        processor.set_controls(noise_reduction, clarity, auto_gain)

        n = block.size
        target_input_gain = float(10.0 ** (input_gain_db / 20.0))
        input_ramp = np.linspace(
            self._in_gain_current, target_input_gain, n, endpoint=False, dtype=np.float32
        )
        self._in_gain_current = target_input_gain
        x = block * input_ramp

        y = processor.process(x)

        volume_ramp = np.linspace(
            self._volume_current, volume, y.size, endpoint=False, dtype=np.float32
        )
        self._volume_current = volume
        y = y * volume_ramp

        fill = ring.size
        error = 1.0 - (fill / self._target_fill if self._target_fill else 1.0)
        correction = float(np.clip(1.0 - 0.0015 * error, 0.997, 1.003))
        self._ratio += 0.05 * (correction - self._ratio)
        y = resampler.process(y, self._ratio)
        ring.write(y)

        now = time.monotonic()
        if now - self._last_level_time >= 0.04:
            self._last_level_time = now
            input_db = self._db(float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))))
            output_db = self._db(float(np.sqrt(np.mean(np.square(y, dtype=np.float64)))))
            self._emit_level(input_db, output_db)

        if now - self._last_stats_time >= 1.0:
            self._last_stats_time = now
            latency = 0.0
            try:
                if self._in_stream is not None:
                    latency += float(self._in_stream.latency)
                if self._out_stream is not None:
                    latency += float(self._out_stream.latency)
            except Exception:
                pass
            latency += processor.latency_samples / max(1, self._in_rate)
            latency += ring.size / max(1, self._out_rate)
            self._emit_stats(latency, self._xruns, self._in_rate)

    @staticmethod
    def _db(value: float) -> float:
        if value <= 1e-9:
            return -90.0
        return float(np.clip(20.0 * np.log10(value), -90.0, 0.0))

    # ------------------------------------------------------------------ #
    # Callback dispatch (wrapped so user code can never break the engine)
    # ------------------------------------------------------------------ #
    def _emit_level(self, input_db: float, output_db: float) -> None:
        try:
            self.on_level(input_db, output_db)
        except Exception:
            pass

    def _emit_error(self, message: str) -> None:
        try:
            self.on_error(message)
        except Exception:
            pass

    def _emit_state(self, state: str) -> None:
        try:
            self.on_state(state)
        except Exception:
            pass

    def _emit_stats(self, latency: float, xruns: int, sample_rate: int) -> None:
        try:
            self.on_stats(latency, xruns, sample_rate)
        except Exception:
            pass
