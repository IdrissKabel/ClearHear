"""Audio device discovery and playback helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import sounddevice as sd


class AudioDeviceError(RuntimeError):
    """Raised when audio devices cannot be queried or opened."""


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    hostapi: str
    samplerate: int
    channels: int
    is_default: bool = False

    @property
    def key(self) -> dict[str, str]:
        return {"name": self.name, "hostapi": self.hostapi}

    @property
    def label(self) -> str:
        return f"{self.name}  ·  {self.hostapi}"


# Prefer the modern Windows backends when the same physical device is exposed
# several times by PortAudio.
_HOST_PRIORITY = {
    "windows wasapi": 0,
    "wasapi": 0,
    "windows directsound": 1,
    "directsound": 1,
    "mme": 2,
    "wdm-ks": 3,
}


def _default_indices() -> tuple[int, int]:
    try:
        defaults = sd.default.device
        return int(defaults[0]), int(defaults[1])
    except Exception:
        return -1, -1


def _group_key(name: str) -> str:
    """Group the same physical device across PortAudio host APIs.

    MME truncates device names to 31 characters while WASAPI and DirectSound
    expose the full name, so compare a normalised prefix instead of the whole
    string.
    """
    return " ".join(name.casefold().split())[:30]


def _collect(kind: str) -> list[AudioDevice]:
    try:
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception as exc:  # pragma: no cover - depends on the machine
        raise AudioDeviceError(f"Unable to query audio devices: {exc}") from exc

    default_in, default_out = _default_indices()
    default_index = default_in if kind == "input" else default_out
    channel_key = "max_input_channels" if kind == "input" else "max_output_channels"

    groups: dict[str, list[tuple[int, dict, str]]] = {}
    for index, info in enumerate(devices):
        if int(info.get(channel_key, 0)) <= 0:
            continue
        name = str(info.get("name", "Unknown device")).strip()
        try:
            hostapi = str(hostapis[int(info["hostapi"])]["name"]).strip()
        except Exception:
            hostapi = "Unknown"
        groups.setdefault(_group_key(name), []).append((index, info, hostapi))

    collected: list[AudioDevice] = []
    for entries in groups.values():
        entries.sort(
            key=lambda entry: (
                _HOST_PRIORITY.get(entry[2].casefold(), 9),
                0 if entry[0] == default_index else 1,
            )
        )
        index, info, hostapi = entries[0]
        is_default = any(entry[0] == default_index for entry in entries)
        collected.append(
            AudioDevice(
                index=index,
                name=str(info.get("name", "Unknown device")).strip(),
                hostapi=hostapi,
                samplerate=int(round(float(info.get("default_samplerate", 48000)))),
                channels=int(info.get(channel_key, 1)),
                is_default=is_default,
            )
        )

    collected.sort(key=lambda device: (not device.is_default, device.name.casefold()))
    return collected


def list_input_devices() -> list[AudioDevice]:
    return _collect("input")


def list_output_devices() -> list[AudioDevice]:
    return _collect("output")


def find_device(devices: Iterable[AudioDevice], key: dict | None) -> AudioDevice | None:
    """Resolve a saved ``{"name", "hostapi"}`` key against the current devices."""
    if not key:
        return None
    name = str(key.get("name", ""))
    hostapi = str(key.get("hostapi", ""))
    for device in devices:
        if device.name == name and device.hostapi == hostapi:
            return device
    for device in devices:
        if device.name == name:
            return device
    return None


def default_device(devices: list[AudioDevice]) -> AudioDevice | None:
    if not devices:
        return None
    for device in devices:
        if device.is_default:
            return device
    return devices[0]


def play_test_tone(device_index: int, duration: float = 0.7) -> None:
    """Play a short, soft chime on the selected output device."""
    info = sd.query_devices(device_index)
    channels = min(2, max(1, int(info["max_output_channels"])))
    samplerate = int(round(float(info["default_samplerate"])))
    frames = max(1, int(samplerate * duration))
    t = np.arange(frames, dtype=np.float64) / samplerate
    tone = 0.16 * np.sin(2.0 * np.pi * 523.25 * t)
    fade = np.minimum(1.0, np.minimum(t / 0.03, (duration - t) / 0.08))
    tone *= np.clip(fade, 0.0, 1.0)
    data = np.repeat(tone[:, None], channels, axis=1).astype(np.float32)
    sd.stop()
    sd.play(data, samplerate, device=device_index, blocking=False)
