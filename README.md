# ClearHear

### Smart Audio Assistant — real-time speech enhancement for classrooms, lecture halls and noisy rooms

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4?logo=windows11&logoColor=white)](https://www.microsoft.com/windows)
[![License: MIT](https://img.shields.io/badge/license-MIT-2BD9A0)](LICENSE)
[![Tests](https://github.com/IdrissKabel/ClearHear/actions/workflows/tests.yml/badge.svg)](https://github.com/IdrissKabel/ClearHear/actions/workflows/tests.yml)
[![Version](https://img.shields.io/badge/version-1.0.0-6C5CE7)](CHANGELOG.md)

![ClearHear main window](docs/screenshot.png)

<p align="center"><em>Live monitor on the left, device selection and processing controls on the right.</em></p>

---

## The problem

In a lecture hall, a meeting room or a busy café, the person speaking is often
audible but not *understandable*. Distance, ventilation noise, crowd murmur and
room echo all bury the consonants that carry meaning.

ClearHear sits between your microphone and your headphones and fixes that in real
time:

```
microphone  ──►  noise reduction  ──►  voice clarity  ──►  headphones
```

It removes steady background noise, boosts the frequencies that make speech
intelligible, keeps loudness consistent and protects your ears from sudden peaks.
**Everything runs locally on your PC** — no account, no cloud, no audio ever
leaves the machine.

> **Status:** the Windows desktop app (Phase 1) is complete and usable. The
> Android companion is planned — see the [roadmap](#-roadmap).

---

## Highlights

| | |
| --- | --- |
| **Live noise reduction** | STFT spectral subtraction with an adaptive noise profile. Fans, air conditioning, traffic rumble and crowd murmur are attenuated while speech is preserved. |
| **Voice clarity** | High-pass filtering plus a speech-presence EQ so consonants and quiet voices cut through. |
| **Consistent loudness** | Gentle compression with optional automatic gain that rides quiet and loud speakers. |
| **Safe output** | A soft limiter keeps peaks below full scale, so a dropped microphone never clips your ears. |
| **Any devices** | Pick any microphone and any headphones independently — different sample rates and clock drift are handled automatically. |
| **Presets** | Classroom, Lecture hall, Meeting, Noisy and Music, plus full manual control. |
| **Live feedback** | Input/output meters, sample rate, latency and dropout counters, and a test tone for the output device. |
| **Remembers your setup** | Devices, preset and slider values are restored on the next launch. |
| **Private by design** | Fully offline processing, no accounts, no telemetry, no recordings. |

---

## Quick start (Windows)

### Option A — one click from source

1. [Download the ZIP](https://github.com/IdrissKabel/ClearHear/archive/refs/heads/main.zip)
   and extract it, or clone the repository:

   ```powershell
   git clone https://github.com/IdrissKabel/ClearHear.git
   cd ClearHear
   ```

2. Double-click **`run.bat`**.
   The first launch creates a virtual environment and installs the dependencies
   (one time, a few minutes). Later launches start immediately.

### Option B — manual setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m clearhear
```

### Option C — standalone executable

Build a self-contained app once (no Python needed afterwards):

```powershell
.\build_windows.bat
```

Then run `dist\ClearHear\ClearHear.exe`.

**Requirements:** Windows 10 or 11 (64-bit), Python 3.10+ for the source version
(tested with 3.14.1), a microphone and headphones. All Python dependencies come
from pip; there is no system SDK to install.

> **Wear headphones.** Using speakers while the microphone is open creates
> feedback (howling). Headphones are not just recommended — they are required
> for a usable experience.

---

## Using ClearHear

1. Pick your **microphone** and **headphones** in the *Devices* card.
   Names are deduplicated, and the WASAPI entry is preferred when a device is
   listed several times.
2. Press **Start listening** (or **F5**). The status bar turns green and the
   meters start moving.
3. Speak normally. Use the **Test** button to confirm that sound comes out of
   the right headphones.
4. Adjust the controls, or click a preset, until speech is clear.

### Controls

| Control | Range | What it does |
| --- | --- | --- |
| **Noise reduction** | 0–100 % | How aggressively steady background noise is removed. Start around 55 %, raise it in a noisy room. |
| **Voice clarity** | 0–100 % | Presence boost around 2.4 kHz plus a little air above 6.5 kHz. |
| **Input gain** | −12 … +24 dB | Pre-amplifies a quiet or distant microphone. |
| **Output volume** | 0–100 % | Listening level in your headphones. |
| **Auto level** | on / off | Slowly rides the gain so quiet and loud speakers sound consistent. |
| **Presets** | 5 + Custom | One-click starting points. Moving any slider switches the preset to *Custom*. |

Device changes are applied the next time you start listening — stop, change the
device, start again.

### Presets

| Preset | Noise reduction | Clarity | Volume | Auto level |
| --- | ---: | ---: | ---: | :---: |
| Classroom | 55 % | 60 % | 85 % | on |
| Lecture hall | 70 % | 65 % | 90 % | on |
| Meeting | 45 % | 50 % | 85 % | on |
| Noisy | 90 % | 75 % | 90 % | on |
| Music | 0 % | 10 % | 80 % | off |

### Keyboard shortcuts

| Key | Action |
| --- | --- |
| `F5` | Start / stop listening |

### Tips for lecture halls

- **Get the microphone closer to the speaker.** A laptop microphone 15 m away
  mostly captures the room; 5–8 m with the laptop pointed at the speaker works
  much better.
- **Use a USB or directional microphone when possible.** It improves the result
  more than any slider.
- **Noise reduction removes steady noise, not echo.** In a very reverberant hall,
  lower your expectations; dereverberation is on the roadmap.
- **Keep headphones on** and start with the *Lecture hall* preset, then raise
  *Input gain* until the input meter peaks around −20 to −12 dB.

---

## How it works

```
microphone ──► input gain ──► noise suppression ──► voice EQ
           ──► compressor ──► auto gain ──► soft limiter ──► volume
           ──► resampler ──► ring buffer ──► headphones
```

**Audio engine**

- **Capture and playback are independent streams.** The microphone and the
  headphones may run at different sample rates (for example 44.1 kHz in,
  48 kHz out). A streaming linear resampler converts between them and nudges its
  ratio to absorb clock drift, so the two devices never drift apart.
- **Bounded queue + processing thread.** The PortAudio callbacks only move
  buffers; all DSP runs on a dedicated thread. The interface stays responsive
  and dropouts stay rare.
- **Ring buffer with dropout accounting.** Overruns and underruns are counted
  and shown in the status bar instead of producing clicks.

**DSP chain**

- **Spectral subtraction.** A 1024-point STFT with 75 % overlap builds a
  percentile-based noise estimate per frequency bin. Gain is smoothed across
  time and frequency to avoid musical noise, and floored so speech is never
  gated away.
- **One SOS cascade for EQ.** High-pass, presence and air filters run in a single
  stable second-order-sections call per block.
- **Block-based compressor.** Level detection and gain are updated every 16
  samples, which keeps the sound smooth without a per-sample Python loop.
- **Soft limiter.** A smooth knee above −1 dBFS guarantees the output stays
  inside full scale.

### Performance

Measured on a typical laptop at 48 kHz: about **20 % of one CPU core** for the
full chain, with roughly **80–100 ms** end-to-end latency at the default 120 ms
buffer. Raise `buffer_ms` in the settings file on slower machines; lower it if
you need tighter latency.

### Tech stack

| Layer | Technology |
| --- | --- |
| Interface | PySide6 (Qt 6) with a custom dark theme |
| Audio I/O | sounddevice / PortAudio, independent input and output streams |
| DSP | NumPy and SciPy (STFT, SOS filters, resampling) |
| Packaging | PyInstaller one-folder build |
| Tests | Python `unittest`, no audio hardware required |
| CI | GitHub Actions on Windows, Python 3.11 / 3.12 / 3.13 |

---

## Project layout

```
ClearHear/
├── clearhear/
│   ├── app.py               application bootstrap, theme, error dialog
│   ├── config.py            JSON settings with validation
│   ├── audio/
│   │   ├── devices.py       device enumeration, deduplication, test tone
│   │   └── engine.py        streams, processing thread, resampler, ring buffer
│   ├── dsp/
│   │   ├── filters.py       biquad / SOS filters and EQ design
│   │   └── processor.py     noise suppression, EQ, compressor, AGC, limiter
│   └── ui/
│       ├── main_window.py   window, wiring, presets, persistence
│       ├── theme.py         dark palette and stylesheet
│       └── widgets.py       orb, meters, toggles, cards, logo, icon
├── tests/test_audio.py      offline DSP and buffering tests
├── tools/make_icon.py       generates the .ico from the vector logo
├── docs/                    screenshot and icon used by this README
├── packaging/clearhear.ico  multi-resolution Windows icon
├── clearhear.spec           PyInstaller build definition (one-folder)
├── clearhear_onefile.spec   PyInstaller build definition (portable .exe)
├── run.bat                  one-click source launcher
├── build_windows.bat        reproducible Windows build (one-folder)
└── build_windows_onefile.bat  reproducible Windows build (single .exe)
```

---

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite covers output length and finiteness for odd block sizes, bit-exact
STFT reconstruction, measured noise attenuation, speech preservation, limiter
bounds, ring-buffer over/underruns and resampler rate conversion. It runs
offline, needs no microphone, and runs on every push through GitHub Actions.

Static checks (optional but recommended before a pull request):

```powershell
pip install ruff
ruff check --select F,E9 clearhear tests tools main.py
```

---

## Building a standalone Windows app

```powershell
.\build_windows.bat
```

What the script does:

1. Creates `.venv` and installs the runtime dependencies if needed.
2. Installs PyInstaller.
3. Regenerates `packaging/clearhear.ico` from the vector logo.
4. Builds `dist\ClearHear\ClearHear.exe` (one-folder build).

The app is CPU-only and has no network dependencies. Build output is not
committed to the repository; distribute the whole `dist\ClearHear` folder,
because the executable depends on its `_internal` directory.

### Single portable executable

If you need **one file** that is easy to send to someone (no folder to keep
together), build the portable variant:

```powershell
.\build_windows_onefile.bat
```

This produces `dist\ClearHear.exe` (about 90 MB). It unpacks itself to a
temporary directory on launch, so the first start takes 5–10 seconds; the file
can be copied or sent on its own. Windows SmartScreen may warn about an
unsigned application — choose **More info → Run anyway**, or sign the
executable with your own code-signing certificate for public distribution.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Howling or echo | Use headphones, lower *Output volume*, or increase the distance between microphone and speakers. |
| Distorted or crackling output | Raise `buffer_ms` in the settings file (default 120 ms) or lower *Input gain*. |
| Quiet microphone | Increase *Input gain*, or select the microphone in Windows **Sound settings → Input** and raise its level. |
| Device list is empty | Connect a microphone and headphones, then press **Refresh**. |
| Duplicate device names | ClearHear merges duplicates and prefers the WASAPI entry, which usually has the best latency. |
| A device change is ignored | Device changes take effect after stopping and restarting listening. |
| `Failed to load Python DLL` when starting the `.exe` | The executable was separated from its files. Extract the **whole ZIP** and keep `ClearHear.exe` in the same folder as `_internal\` — never copy the `.exe` alone — or use the single portable executable. |
| The app does not start after download | Right-click the ZIP → **Properties** → tick **Unblock** → extract again. Antivirus may also have quarantined a DLL; restore it or add an exclusion. |
| Crackles only in the packaged app | Make sure the whole `dist\ClearHear` folder was copied, not just the `.exe`. |

Settings are stored in
`%LOCALAPPDATA%\ClearHear\ClearHear\settings.json`.
Delete that file to reset the app to its defaults.

---

## Privacy

ClearHear does not record, store or upload audio. The signal is processed in
memory and played straight to your headphones. There is no account, no
analytics, no network access and no telemetry.

---

## 🗺 Roadmap

- [x] **Phase 1 — Windows PC (this release):** capture, enhancement, headphone
      playback, device selection, presets, packaging.
- [ ] **Phase 2 — Android companion:** Kotlin + Jetpack Compose app using
      `AudioRecord` and `AudioTrack`, with a Wi-Fi/WebSocket link so the phone
      can act as the microphone and the PC as the audio processor.
- [ ] **Phase 3 — Extras:** per-application output routing, room profiles,
      dereverberation and a recording mode with noise-reduced exports.

Ideas and votes are welcome in
[Issues](https://github.com/IdrissKabel/ClearHear/issues).

---

## Contributing

Bug reports, feature ideas and pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, test command and
coding guidelines.

If ClearHear helps you follow a lecture or a meeting more easily, a ⭐ on the
repository is appreciated.

---

## License

ClearHear is released under the [MIT License](LICENSE). You are free to use,
modify and share it, including commercially, provided the copyright notice and
permission notice are kept.

---

<p align="center">Made by <a href="https://github.com/IdrissKabel">Idriss Kabel</a> · Version 1.0.0</p>
