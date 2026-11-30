"""Digital signal processing building blocks for ClearHear."""

from .processor import AudioProcessor, ProcessorParams, soft_clip
from .filters import Biquad, SOSFilter, highpass, low_shelf, peaking_eq, high_shelf

__all__ = [
    "AudioProcessor",
    "ProcessorParams",
    "soft_clip",
    "Biquad",
    "SOSFilter",
    "highpass",
    "low_shelf",
    "peaking_eq",
    "high_shelf",
]
