# Contributing to ClearHear

Thanks for taking the time to improve ClearHear. This guide covers the local
setup, the test suite and the few conventions used in the codebase.

## Development setup

```powershell
git clone https://github.com/IdrissKabel/ClearHear.git
cd ClearHear
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Python 3.10 or newer is required. On Windows, `run.bat` performs the same setup
automatically.

## Running the app

```powershell
.\.venv\Scripts\python.exe -m clearhear
```

In VS Code, open the folder, select `.venv\Scripts\python.exe` as the
interpreter and press **F5**. The repository includes a launch configuration in
`.vscode/launch.json`; you can also run the command above in the integrated
terminal.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests are offline and do not open audio devices, so they can run on CI and on a
machine without a microphone. Please add a test for every DSP or buffering
change.

## Code style

- Follow the existing structure, naming and type hints (PEP 8, `from __future__
  import annotations`).
- Keep the audio callbacks free of heavy work: DSP belongs in the processing
  thread.
- Do not add runtime dependencies without a strong reason; the app intentionally
  avoids `noisereduce`, `numba` and similar heavy packages.
- Run a quick static check before opening a pull request:

```powershell
pip install ruff
ruff check --select F,E9 clearhear tests tools main.py
```

## Where things live

| Area | Files |
| --- | --- |
| Audio capture and playback | `clearhear/audio/engine.py`, `clearhear/audio/devices.py` |
| Noise reduction, EQ, dynamics | `clearhear/dsp/processor.py`, `clearhear/dsp/filters.py` |
| Interface and wiring | `clearhear/ui/main_window.py`, `clearhear/ui/widgets.py` |
| Theme | `clearhear/ui/theme.py` |
| Settings | `clearhear/config.py` |
| Packaging | `clearhear.spec`, `build_windows.bat`, `tools/make_icon.py` |

## Pull requests

1. Fork the repository and create a branch: `git checkout -b fix/short-name`.
2. Keep commits focused and write a clear message.
3. Describe what you changed, why, and how you tested it.
4. Update the README if user-facing behaviour changes.

By contributing you agree that your work is released under the project's
[MIT License](LICENSE).
