# Changelog

All notable changes to ClearHear are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Portable single-file build (`build_windows_onefile.bat` → `dist\ClearHear.exe`)
  for sharing an executable without its `_internal` folder.

### Planned

- Android companion app (Kotlin + Jetpack Compose) with a Wi-Fi/WebSocket link
  to the PC.
- Per-application output routing and room profiles.

## [1.0.0] — 2026-11-30

### Added

- Real-time microphone capture, enhancement and headphone playback.
- STFT spectral-subtraction noise reduction with an adaptive noise profile.
- Voice clarity EQ, compressor, automatic gain and soft limiter.
- Independent input/output streams with adaptive resampling and clock-drift
  compensation.
- Device selection with deduplication, WASAPI preference and test tone.
- Live input/output meters, sample rate, latency and dropout statistics.
- Five presets (Classroom, Lecture hall, Meeting, Noisy, Music) and manual
  controls for noise reduction, clarity, input gain and output volume.
- Persistent settings, F5 start/stop shortcut and a dark custom interface.
- Offline test suite covering DSP, ring buffer and resampler behaviour.
- PyInstaller packaging for a standalone Windows build.

[Unreleased]: https://github.com/IdrissKabel/ClearHear/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/IdrissKabel/ClearHear/releases/tag/v1.0.0
