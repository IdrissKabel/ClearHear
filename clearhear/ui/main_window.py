"""ClearHear main window."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..audio import (
    AudioDevice,
    AudioDeviceError,
    AudioEngine,
    EngineSettings,
    default_device,
    find_device,
    list_input_devices,
    list_output_devices,
    play_test_tone,
)
from ..config import AppSettings
from .widgets import (
    Card,
    HLine,
    LevelMeter,
    LogoWidget,
    MicOrb,
    MiniStat,
    SliderRow,
    StatusPill,
    ToggleSwitch,
    app_icon,
    divider,
)

PRESETS: dict[str, dict[str, object]] = {
    "Classroom": {
        "noise_reduction": 55,
        "clarity": 60,
        "volume": 85,
        "auto_gain": True,
    },
    "Lecture hall": {
        "noise_reduction": 70,
        "clarity": 65,
        "volume": 90,
        "auto_gain": True,
    },
    "Meeting": {
        "noise_reduction": 45,
        "clarity": 50,
        "volume": 85,
        "auto_gain": True,
    },
    "Noisy": {
        "noise_reduction": 90,
        "clarity": 75,
        "volume": 90,
        "auto_gain": True,
    },
    "Music": {
        "noise_reduction": 0,
        "clarity": 10,
        "volume": 80,
        "auto_gain": False,
    },
}

_HOST_SHORT = {
    "windows wasapi": "WASAPI",
    "wasapi": "WASAPI",
    "windows directsound": "DirectSound",
    "directsound": "DirectSound",
    "mme": "MME",
    "wdm-ks": "WDM-KS",
}


class EngineBridge(QObject):
    """Queued signals from the audio threads to the GUI thread."""

    levels = Signal(float, float)
    state = Signal(str)
    error = Signal(str)
    stats = Signal(float, int, int)


class MainWindow(QWidget):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.engine = AudioEngine()
        self._bridge = EngineBridge(self)

        self._input_devices: list[AudioDevice] = []
        self._output_devices: list[AudioDevice] = []
        self._preset_buttons: dict[str, QPushButton] = {}
        self._current_preset = "Custom"
        self._loading = True
        self._listening = False
        self._busy = False

        self.setWindowTitle("ClearHear – Smart Audio Assistant")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1000, 760)
        self.resize(1180, 830)

        self._build_ui()
        self._connect_signals()
        self._load_settings()
        self._refresh_devices()
        self._loading = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save_settings)

        self._apply_preset_highlight(self._current_preset)
        self._set_ui_idle()

        self.engine.on_level = lambda input_db, output_db: self._bridge.levels.emit(
            input_db, output_db
        )
        self.engine.on_state = lambda state: self._bridge.state.emit(state)
        self.engine.on_error = lambda message: self._bridge.error.emit(message)
        self.engine.on_stats = (
            lambda latency, xruns, rate: self._bridge.stats.emit(latency, xruns, rate)
        )

        self._hook_bridge()

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 22, 28, 14)
        outer.setSpacing(18)

        outer.addWidget(self._build_header())

        content = QHBoxLayout()
        content.setSpacing(18)
        content.addWidget(self._build_monitor_card(), 0)
        content.addWidget(self._build_side_panel(), 1)
        outer.addLayout(content, 1)

        outer.addWidget(self._build_footer())

        container = QVBoxLayout(self)
        container.setContentsMargins(0, 0, 0, 0)
        container.addWidget(root)

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(12)

        layout.addWidget(LogoWidget(46))

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("ClearHear")
        title.setObjectName("title")
        subtitle = QLabel("SMART AUDIO ASSISTANT")
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        layout.addLayout(titles)
        layout.addStretch(1)

        self.status_pill = StatusPill("Idle")
        layout.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_monitor_card(self) -> Card:
        card = Card()
        card.setFixedWidth(376)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(11)

        eyebrow = QLabel("LIVE MONITOR")
        eyebrow.setObjectName("fieldLabel")
        layout.addWidget(eyebrow)

        self.orb = MicOrb()
        layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignHCenter)

        self.orb_title = QLabel("Ready when you are")
        self.orb_title.setObjectName("orbTitle")
        self.orb_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.orb_title)

        self.orb_hint = QLabel(
            "Choose your microphone and output, then start listening."
        )
        self.orb_hint.setObjectName("muted")
        self.orb_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.orb_hint.setWordWrap(True)
        self.orb_hint.setMinimumHeight(30)
        layout.addWidget(self.orb_hint)

        self.start_button = QPushButton("Start listening")
        self.start_button.setObjectName("primary")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.setMinimumHeight(46)
        self.start_button.setToolTip("Start or stop live enhancement (F5)")
        layout.addWidget(self.start_button)

        layout.addSpacing(2)
        layout.addWidget(HLine())
        layout.addSpacing(2)

        self.input_meter, self.input_db_label = self._add_meter(layout, "INPUT LEVEL")
        self.output_meter, self.output_db_label = self._add_meter(
            layout, "OUTPUT LEVEL"
        )

        stats = QWidget()
        stats_layout = QHBoxLayout(stats)
        stats_layout.setContentsMargins(0, 6, 0, 0)
        stats_layout.setSpacing(10)
        self.sample_rate_stat = MiniStat("Sample rate", "—")
        self.latency_stat = MiniStat("Latency", "—")
        self.dropout_stat = MiniStat("Dropouts", "0")
        stats_layout.addWidget(self.sample_rate_stat, 1)
        stats_layout.addWidget(divider())
        stats_layout.addWidget(self.latency_stat, 1)
        stats_layout.addWidget(divider())
        stats_layout.addWidget(self.dropout_stat, 1)
        layout.addWidget(stats)

        tip = QLabel("Tip: wear headphones to prevent audio feedback.")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        layout.addStretch(1)
        layout.addWidget(tip)
        return card

    def _add_meter(
        self, layout: QVBoxLayout, title: str
    ) -> tuple[LevelMeter, QLabel]:
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(5)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        name = QLabel(title)
        name.setObjectName("fieldLabel")
        value = QLabel("-∞ dB")
        value.setObjectName("muted")
        top.addWidget(name)
        top.addStretch(1)
        top.addWidget(value)
        row_layout.addLayout(top)

        meter = LevelMeter()
        row_layout.addWidget(meter)
        layout.addWidget(row)
        return meter, value

    def _build_side_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(self._build_devices_card())
        layout.addWidget(self._build_processing_card())
        layout.addStretch(1)
        return panel

    def _build_devices_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(9)

        header = QHBoxLayout()
        title = QLabel("Devices")
        title.setObjectName("cardTitle")
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("ghost")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.setToolTip("Rescan connected audio devices")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        layout.addSpacing(2)
        layout.addWidget(self._field_label("MICROPHONE"))
        self.input_combo = self._make_combo()
        layout.addWidget(self.input_combo)

        layout.addSpacing(2)
        layout.addWidget(self._field_label("OUTPUT"))
        output_row = QHBoxLayout()
        output_row.setSpacing(8)
        self.output_combo = self._make_combo()
        self.test_button = QPushButton("Test")
        self.test_button.setObjectName("ghost")
        self.test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_button.setFixedWidth(70)
        self.test_button.setMinimumHeight(38)
        self.test_button.setToolTip("Play a short tone on the selected output")
        output_row.addWidget(self.output_combo, 1)
        output_row.addWidget(self.test_button)
        layout.addLayout(output_row)

        self.device_hint = QLabel(
            "Changes take effect the next time you start listening."
        )
        self.device_hint.setObjectName("muted")
        self.device_hint.setWordWrap(True)
        self.device_hint.setMinimumHeight(18)
        layout.addWidget(self.device_hint)
        return card

    def _build_processing_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(13)

        header = QHBoxLayout()
        title = QLabel("Audio processing")
        title.setObjectName("cardTitle")
        auto_label = QLabel("Auto level")
        auto_label.setObjectName("sliderLabel")
        self.auto_gain_toggle = ToggleSwitch()
        self.auto_gain_toggle.setToolTip(
            "Keep the speech level consistent automatically"
        )
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(auto_label)
        header.addWidget(self.auto_gain_toggle)
        layout.addLayout(header)

        self.noise_row = SliderRow("Noise reduction", 0, 100, 60, "%")
        self.noise_row.slider.setToolTip(
            "Attenuate steady background noise such as fans, traffic or chatter"
        )
        self.clarity_row = SliderRow("Voice clarity", 0, 100, 60, "%")
        self.clarity_row.slider.setToolTip(
            "Boost the presence band so speech cuts through more clearly"
        )
        self.gain_row = SliderRow("Input gain", -12, 24, 0, " dB")
        self.gain_row.slider.setToolTip(
            "Pre-amplify a quiet microphone; avoid boosting too much"
        )
        self.volume_row = SliderRow("Output volume", 0, 100, 85, "%")
        self.volume_row.slider.setToolTip("Listening volume in your headphones")

        layout.addWidget(self.noise_row)
        layout.addWidget(self.clarity_row)
        layout.addWidget(self.gain_row)
        layout.addWidget(self.volume_row)

        presets_label = QLabel("PRESETS")
        presets_label.setObjectName("fieldLabel")
        layout.addWidget(presets_label)

        presets_row = QHBoxLayout()
        presets_row.setSpacing(6)
        for name in PRESETS:
            chip = QPushButton(name)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(
                lambda _checked=False, preset=name: self._on_preset_clicked(preset)
            )
            self._preset_buttons[name] = chip
            presets_row.addWidget(chip)
        presets_row.addStretch(1)
        layout.addLayout(presets_row)
        return card

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    @staticmethod
    def _make_combo() -> QComboBox:
        combo = QComboBox()
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setMinimumContentsLength(24)
        combo.setMinimumHeight(40)
        combo.setCursor(Qt.CursorShape.PointingHandCursor)
        return combo

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(2, 0, 2, 0)
        left = QLabel(
            f"ClearHear {__version__}  ·  Processed locally on this device"
        )
        left.setObjectName("muted")
        right = QLabel("F5  ·  start / stop")
        right.setObjectName("muted")
        layout.addWidget(left)
        layout.addStretch(1)
        layout.addWidget(right)
        return footer

    # ------------------------------------------------------------------ #
    # Signals & state
    # ------------------------------------------------------------------ #
    def _connect_signals(self) -> None:
        self.start_button.clicked.connect(self._toggle_listening)
        self.orb.clicked.connect(self._toggle_listening)
        self.refresh_button.clicked.connect(self._refresh_devices)
        self.test_button.clicked.connect(self._play_test_tone)

        for row in (self.noise_row, self.clarity_row, self.gain_row, self.volume_row):
            row.valueChanged.connect(self._on_controls_changed)
        self.auto_gain_toggle.toggled.connect(self._on_controls_changed)

        self.input_combo.currentIndexChanged.connect(self._on_devices_changed)
        self.output_combo.currentIndexChanged.connect(self._on_devices_changed)

        self._shortcut = QShortcut(QKeySequence("F5"), self)
        self._shortcut.activated.connect(self._toggle_listening)

    def _hook_bridge(self) -> None:
        self._bridge.levels.connect(self._on_levels)
        self._bridge.stats.connect(self._on_stats)
        self._bridge.error.connect(self._on_engine_error)
        self._bridge.state.connect(self._on_engine_state)

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    def _load_settings(self) -> None:
        self._loading = True
        self.noise_row.set_value(round(float(self.settings.get("noise_reduction")) * 100))
        self.clarity_row.set_value(round(float(self.settings.get("clarity")) * 100))
        self.volume_row.set_value(round(float(self.settings.get("volume")) * 100))
        self.gain_row.set_value(int(round(float(self.settings.get("input_gain_db")))))
        self.auto_gain_toggle.setChecked(bool(self.settings.get("auto_gain")))
        preset = str(self.settings.get("preset", "Custom"))
        self._current_preset = preset if preset in PRESETS else "Custom"
        self._loading = False

    def _save_settings(self) -> None:
        self.settings.update(
            {
                "input_device": self.input_combo.currentData(),
                "output_device": self.output_combo.currentData(),
                "noise_reduction": self.noise_row.value() / 100.0,
                "clarity": self.clarity_row.value() / 100.0,
                "volume": self.volume_row.value() / 100.0,
                "input_gain_db": float(self.gain_row.value()),
                "auto_gain": self.auto_gain_toggle.isChecked(),
                "preset": self._current_preset,
            }
        )
        self.settings.save()

    def _schedule_save(self) -> None:
        if hasattr(self, "_save_timer") and not self._save_timer.isActive():
            self._save_timer.start()

    # ------------------------------------------------------------------ #
    # Device handling
    # ------------------------------------------------------------------ #
    def _refresh_devices(self) -> None:
        try:
            inputs = list_input_devices()
            outputs = list_output_devices()
        except AudioDeviceError as exc:
            self._input_devices = []
            self._output_devices = []
            self._fill_combo(self.input_combo, [], "No microphone found")
            self._fill_combo(self.output_combo, [], "No output found")
            self.device_hint.setText(str(exc))
            self.device_hint.setStyleSheet("color: #FF9898;")
            self.start_button.setEnabled(False)
            self.test_button.setEnabled(False)
            if not self._listening:
                self._set_status("error")
            return

        self._input_devices = inputs
        self._output_devices = outputs
        self.device_hint.setStyleSheet("")
        self.device_hint.setText("Changes take effect the next time you start listening.")
        if not self._listening:
            self._set_status("idle")

        current_in = self.input_combo.currentData()
        current_out = self.output_combo.currentData()
        wanted_in = current_in or self.settings.get("input_device")
        wanted_out = current_out or self.settings.get("output_device")

        self._fill_combo(self.input_combo, inputs, "No microphone found", wanted_in)
        self._fill_combo(self.output_combo, outputs, "No output found", wanted_out)

        available = bool(inputs and outputs)
        self.start_button.setEnabled(available)
        self.test_button.setEnabled(bool(outputs) and not self._listening)
        if not available:
            self.device_hint.setText(
                "No audio devices were found. Connect a microphone and headphones, "
                "then press Refresh."
            )

    def _fill_combo(
        self,
        combo: QComboBox,
        devices: list[AudioDevice],
        empty_text: str,
        wanted_key: dict | None = None,
    ) -> None:
        combo.blockSignals(True)
        try:
            combo.clear()
            if not devices:
                combo.addItem(empty_text, None)
                combo.setEnabled(False)
                return

            combo.setEnabled(not self._listening)
            for device in devices:
                combo.addItem(self._device_label(device), device.key)
                index = combo.count() - 1
                combo.setItemData(
                    index,
                    f"{device.name}\n{device.hostapi} · {device.samplerate} Hz",
                    Qt.ItemDataRole.ToolTipRole,
                )

            target = find_device(devices, wanted_key) or default_device(devices)
            if target is not None:
                for index in range(combo.count()):
                    data = combo.itemData(index)
                    if (
                        isinstance(data, dict)
                        and data.get("name") == target.name
                        and data.get("hostapi") == target.hostapi
                    ):
                        combo.setCurrentIndex(index)
                        break
        finally:
            combo.blockSignals(False)

    @staticmethod
    def _device_label(device: AudioDevice) -> str:
        name = device.name
        if len(name) > 54:
            name = name[:51].rstrip() + "…"
        host = _HOST_SHORT.get(device.hostapi.casefold(), device.hostapi)
        return f"{name}  ·  {host}"

    def _selected_input(self) -> AudioDevice | None:
        return find_device(self._input_devices, self.input_combo.currentData())

    def _selected_output(self) -> AudioDevice | None:
        return find_device(self._output_devices, self.output_combo.currentData())

    def _on_devices_changed(self, _index: int = 0) -> None:
        if self._loading:
            return
        self.test_button.setEnabled(bool(self._output_devices) and not self._listening)
        self._schedule_save()

    def _play_test_tone(self) -> None:
        if self._listening:
            return
        device = self._selected_output()
        if device is None:
            QMessageBox.warning(
                self, "No output selected", "Select an output device first."
            )
            return
        try:
            play_test_tone(device.index)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Cannot play the test tone",
                f"The selected output could not be used:\n\n{exc}",
            )

    # ------------------------------------------------------------------ #
    # Processing controls
    # ------------------------------------------------------------------ #
    def _on_controls_changed(self, *_args) -> None:
        if self._loading:
            return
        self._apply_preset_highlight("Custom")
        self._push_controls()
        self._schedule_save()

    def _push_controls(self) -> None:
        self.engine.update_controls(
            noise_reduction=self.noise_row.value() / 100.0,
            clarity=self.clarity_row.value() / 100.0,
            auto_gain=self.auto_gain_toggle.isChecked(),
            volume=self.volume_row.value() / 100.0,
            input_gain_db=float(self.gain_row.value()),
        )

    def _on_preset_clicked(self, name: str) -> None:
        preset = PRESETS[name]
        self._loading = True
        self.noise_row.set_value(int(preset["noise_reduction"]))
        self.clarity_row.set_value(int(preset["clarity"]))
        self.volume_row.set_value(int(preset["volume"]))
        self.auto_gain_toggle.setChecked(bool(preset["auto_gain"]))
        self._loading = False
        self._apply_preset_highlight(name)
        self._push_controls()
        self._schedule_save()

    def _apply_preset_highlight(self, name: str) -> None:
        self._current_preset = name if name in PRESETS else "Custom"
        for preset_name, button in self._preset_buttons.items():
            button.setChecked(preset_name == self._current_preset)

    # ------------------------------------------------------------------ #
    # Listening
    # ------------------------------------------------------------------ #
    def _toggle_listening(self) -> None:
        if self._busy:
            return
        if self.engine.is_running:
            self._stop_listening()
        else:
            self._start_listening()

    def _start_listening(self) -> None:
        if self._busy:
            return

        input_device = self._selected_input()
        output_device = self._selected_output()
        if input_device is None or output_device is None:
            QMessageBox.warning(
                self,
                "Audio devices required",
                "Select a microphone and an output device before starting.",
            )
            return

        self._busy = True
        self._set_status("starting")
        self.orb_title.setText("Connecting…")
        self.orb_hint.setText("Opening the microphone and output devices.")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.engine.start(
                EngineSettings(
                    input_device=input_device.index,
                    output_device=output_device.index,
                    noise_reduction=self.noise_row.value() / 100.0,
                    clarity=self.clarity_row.value() / 100.0,
                    auto_gain=self.auto_gain_toggle.isChecked(),
                    volume=self.volume_row.value() / 100.0,
                    input_gain_db=float(self.gain_row.value()),
                    buffer_ms=int(self.settings.get("buffer_ms", 120)),
                )
            )
        except Exception as exc:
            self._set_ui_idle()
            self._set_status("error")
            QMessageBox.critical(self, "Cannot start listening", str(exc))
            self._refresh_devices()
            return
        finally:
            QApplication.restoreOverrideCursor()
            self._busy = False

        self._listening = True
        self._set_ui_running(output_device)
        self._save_settings()

    def _stop_listening(self) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            self.engine.stop()
        finally:
            self._busy = False
        self._listening = False
        self._set_ui_idle()
        self._save_settings()

    def _set_ui_running(self, output_device: AudioDevice) -> None:
        self._listening = True
        self._set_status("live")
        self.start_button.setText("Stop listening")
        self.start_button.setProperty("active", True)
        self._repolish(self.start_button)
        self.orb.set_active(True)
        self.orb_title.setText("Listening")
        self.orb_hint.setText(
            f"Enhanced audio is playing through {output_device.name}."
        )
        self.input_combo.setEnabled(False)
        self.output_combo.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.test_button.setEnabled(False)

    def _set_ui_idle(self) -> None:
        self._listening = False
        self._set_status("idle")
        self.start_button.setText("Start listening")
        self.start_button.setProperty("active", False)
        self._repolish(self.start_button)
        self.orb.set_active(False)
        self.orb_title.setText("Ready when you are")
        self.orb_hint.setText(
            "Choose your microphone and output, then start listening."
        )
        self.input_combo.setEnabled(bool(self._input_devices))
        self.output_combo.setEnabled(bool(self._output_devices))
        self.refresh_button.setEnabled(True)
        self.test_button.setEnabled(bool(self._output_devices))
        self.input_meter.reset()
        self.output_meter.reset()
        self.input_db_label.setText("-∞ dB")
        self.output_db_label.setText("-∞ dB")
        self.sample_rate_stat.set_value("—")
        self.latency_stat.set_value("—")
        self.dropout_stat.set_value("0")

    def _set_status(self, state: str) -> None:
        labels = {
            "idle": "Idle",
            "starting": "Starting",
            "live": "Live",
            "error": "Error",
        }
        self.status_pill.setText(labels.get(state, state.title()))
        self.status_pill.set_state(state)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    # ------------------------------------------------------------------ #
    # Engine events
    # ------------------------------------------------------------------ #
    def _on_levels(self, input_db: float, output_db: float) -> None:
        if not self._listening:
            return
        self.input_meter.set_level_db(input_db)
        self.output_meter.set_level_db(output_db)
        self.input_db_label.setText(self._format_db(input_db))
        self.output_db_label.setText(self._format_db(output_db))
        self.orb.set_level_db(output_db)

    def _on_stats(self, latency: float, xruns: int, sample_rate: int) -> None:
        if not self._listening:
            return
        self.sample_rate_stat.set_value(f"{sample_rate / 1000:.1f} kHz")
        self.latency_stat.set_value(f"~{latency * 1000:.0f} ms")
        self.dropout_stat.set_value(str(xruns))

    def _on_engine_state(self, state: str) -> None:
        if state == "stopped" and self._listening:
            self._listening = False
            self._set_ui_idle()

    def _on_engine_error(self, message: str) -> None:
        was_listening = self._listening
        self._listening = False
        try:
            self.engine.stop()
        except Exception:
            pass
        self._set_ui_idle()
        self._set_status("error")
        if was_listening:
            QMessageBox.critical(self, "Audio problem", message)

    @staticmethod
    def _format_db(db: float) -> str:
        if db <= -89.5:
            return "-∞ dB"
        return f"{db:.0f} dB"

    # ------------------------------------------------------------------ #
    # Window lifecycle
    # ------------------------------------------------------------------ #
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._save_settings()
        try:
            self.engine.stop()
        except Exception:
            pass
        super().closeEvent(event)
