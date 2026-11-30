"""Application settings persisted as JSON in the per-user config directory."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStandardPaths

DEFAULTS: dict[str, Any] = {
    "input_device": None,
    "output_device": None,
    "noise_reduction": 0.55,
    "clarity": 0.60,
    "volume": 0.85,
    "input_gain_db": 0.0,
    "auto_gain": True,
    "preset": "Classroom",
    "buffer_ms": 120,
}

_PRESET_NAMES = {"Classroom", "Lecture hall", "Meeting", "Noisy", "Music", "Custom"}


def _clamp(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


class AppSettings:
    """Tiny, forgiving settings store."""

    def __init__(self) -> None:
        location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation
        )
        base = Path(location) if location else Path.home() / ".clearhear"
        self.path = base / "settings.json"
        self._lock = threading.Lock()
        self.values: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return

        merged = dict(DEFAULTS)
        merged.update({key: value for key, value in raw.items() if key in DEFAULTS})

        # Validate each value; a corrupt file must never prevent startup.
        merged["noise_reduction"] = _clamp(_as_float(merged["noise_reduction"], 0.6), 0, 1)
        merged["clarity"] = _clamp(_as_float(merged["clarity"], 0.6), 0, 1)
        merged["volume"] = _clamp(_as_float(merged["volume"], 0.85), 0, 1)
        merged["input_gain_db"] = _clamp(
            _as_float(merged["input_gain_db"], 0.0), -12, 24
        )
        merged["buffer_ms"] = int(_clamp(_as_float(merged["buffer_ms"], 120), 50, 400))
        merged["auto_gain"] = bool(merged["auto_gain"])
        if merged["preset"] not in _PRESET_NAMES:
            merged["preset"] = "Custom"
        for key in ("input_device", "output_device"):
            value = merged.get(key)
            if not (
                isinstance(value, dict)
                and isinstance(value.get("name"), str)
                and isinstance(value.get("hostapi"), str)
            ):
                merged[key] = None

        self.values = merged

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, DEFAULTS.get(key, default))

    def update(self, values: dict[str, Any]) -> None:
        with self._lock:
            for key, value in values.items():
                if key in DEFAULTS:
                    self.values[key] = value

    def save(self) -> None:
        with self._lock:
            data = dict(self.values)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".json.tmp")
            temp.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            os.replace(temp, self.path)
        except OSError:
            # Settings are a convenience; never crash because of them.
            pass


def _as_float(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback
