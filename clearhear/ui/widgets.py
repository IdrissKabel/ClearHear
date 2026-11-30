"""Custom painted widgets used by the ClearHear interface."""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .theme import ACCENT, ACCENT_ALT

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(
        a.redF() + (b.redF() - a.redF()) * t,
        a.greenF() + (b.greenF() - a.greenF()) * t,
        a.blueF() + (b.blueF() - a.blueF()) * t,
        a.alphaF() + (b.alphaF() - a.alphaF()) * t,
    )


def _render_icon(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    rect = QRectF(0, 0, size, size)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor(ACCENT))
    gradient.setColorAt(1.0, QColor(ACCENT_ALT))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, size * 0.23, size * 0.23)

    heights = (0.22, 0.42, 0.60, 0.42, 0.22)
    bar_width = size * 0.075
    gap = size * 0.055
    total = len(heights) * bar_width + (len(heights) - 1) * gap
    x = (size - total) / 2.0
    painter.setBrush(QColor(4, 22, 16, 235))
    for height in heights:
        h = size * height
        painter.drawRoundedRect(
            QRectF(x, (size - h) / 2.0, bar_width, h),
            bar_width / 2.0,
            bar_width / 2.0,
        )
        x += bar_width + gap

    painter.end()
    return pixmap


def app_icon(size: int | None = None) -> QIcon:
    """Draw the application icon at runtime (no external assets needed).

    With no argument a multi-resolution icon is returned so Windows can pick a
    crisp bitmap for the title bar, taskbar and Alt-Tab at every DPI.
    """
    if size is not None:
        return QIcon(_render_icon(size))

    icon = QIcon()
    for edge in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render_icon(edge))
    return icon


# --------------------------------------------------------------------------- #
# Widgets
# --------------------------------------------------------------------------- #


class Card(QFrame):
    """Rounded surface used for every panel."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setFrameShape(QFrame.Shape.NoFrame)


class HLine(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet("background: #1B2938; border: none;")


class LogoWidget(QWidget):
    def __init__(self, size: int = 46, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = max(1, min(self.width(), self.height()))
        rect = QRectF(0, 0, size, size)

        gradient = QLinearGradient(0, 0, size, size)
        gradient.setColorAt(0.0, QColor(ACCENT))
        gradient.setColorAt(1.0, QColor(ACCENT_ALT))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, size * 0.26, size * 0.26)

        heights = (0.24, 0.44, 0.62, 0.44, 0.24)
        bar_width = size * 0.078
        gap = size * 0.055
        total = len(heights) * bar_width + (len(heights) - 1) * gap
        x = (size - total) / 2.0
        painter.setBrush(QColor(4, 22, 16, 235))
        for height in heights:
            h = size * height
            painter.drawRoundedRect(
                QRectF(x, (size - h) / 2.0, bar_width, h),
                bar_width / 2.0,
                bar_width / 2.0,
            )
            x += bar_width + gap
        painter.end()


class StatusPill(QLabel):
    def __init__(self, text: str = "Idle", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("statusPill")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(24)
        self.set_state("idle")

    def set_state(self, state: str) -> None:
        self.setProperty("state", state)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()


class MiniStat(QWidget):
    def __init__(self, title: str, value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("fieldLabel")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("statValue")

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class LevelMeter(QWidget):
    """Segmented peak meter with fast attack and slow release."""

    def __init__(self, segments: int = 26, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._segments = segments
        self._target = 0.0
        self._value = 0.0
        self._peak = 0.0
        self._peak_hold = 0
        self.setMinimumHeight(16)
        self.setMaximumHeight(16)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_level_db(self, db: float) -> None:
        self._target = max(0.0, min(1.0, (float(db) + 60.0) / 60.0))

    def reset(self) -> None:
        self._target = 0.0
        self._value = 0.0
        self._peak = 0.0
        self._peak_hold = 0
        self.update()

    def _tick(self) -> None:
        if self._target > self._value:
            self._value += (self._target - self._value) * 0.55
        else:
            self._value += (self._target - self._value) * 0.10

        if self._value >= self._peak:
            self._peak = self._value
            self._peak_hold = 0
        else:
            self._peak_hold += 1
            if self._peak_hold > 24:
                self._peak = max(self._value, self._peak - 0.012)
        self.update()

    @staticmethod
    def _segment_color(fraction: float) -> QColor:
        stops = (
            (0.00, QColor("#2BD9A0")),
            (0.62, QColor("#4AE0C8")),
            (0.84, QColor("#FFC857")),
            (1.00, QColor("#FF6B6B")),
        )
        for index in range(1, len(stops)):
            pos, color = stops[index]
            prev_pos, prev_color = stops[index - 1]
            if fraction <= pos:
                t = (fraction - prev_pos) / max(1e-6, pos - prev_pos)
                return _mix(prev_color, color, t)
        return stops[-1][1]

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()
        gap = 2.0
        seg_width = max(2.0, (width - gap * (self._segments - 1)) / self._segments)

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(self._segments):
            x = index * (seg_width + gap)
            fraction = (index + 0.5) / self._segments
            if fraction <= self._value:
                painter.setBrush(self._segment_color(fraction))
            else:
                painter.setBrush(QColor("#16222E"))
            painter.drawRoundedRect(QRectF(x, 2.0, seg_width, height - 4.0), 1.6, 1.6)

        if self._peak > 0.03:
            peak_index = min(self._segments - 1, int(self._peak * self._segments))
            x = peak_index * (seg_width + gap)
            painter.setPen(QPen(QColor(255, 255, 255, 200), 1.4))
            painter.drawLine(QPointF(x + seg_width * 0.5, 2.0), QPointF(x + seg_width * 0.5, height - 2.0))
        painter.end()


class ToggleSwitch(QAbstractButton):
    """Small animated iOS-style switch."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)

        self._offset = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_animation)

        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def _on_animation(self, value) -> None:
        self._offset = float(value)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(46, 26)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 3, self.width(), self.height() - 6)

        track_on = QColor(ACCENT)
        track_off = QColor("#22344A")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_mix(track_off, track_on, self._offset))
        painter.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)

        diameter = self.height() - 12.0
        x = 5.0 + (self.width() - diameter - 10.0) * self._offset
        knob = QRectF(x, 6.0, diameter, diameter)
        painter.setBrush(QColor(0, 0, 0, 55))
        painter.drawEllipse(knob.translated(0, 1.2))
        painter.setBrush(QColor("#F4FBFF"))
        painter.drawEllipse(knob)
        painter.end()


class MicOrb(QWidget):
    """Large circular start control with a microphone glyph and pulse."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(176, 176)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Start or stop listening")
        self._active = False
        self._hover = False
        self._level = 0.0
        self._phase = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        if self._active:
            self._timer.start()
        else:
            self._timer.stop()
            self._level = 0.0
            self._phase = 0.0
        self.update()

    def set_level_db(self, db: float) -> None:
        self._level = max(0.0, min(1.0, (float(db) + 55.0) / 55.0))
        if self._active:
            self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = min(self.width(), self.height()) / 2.0 - 9.0

        accent = QColor(ACCENT)
        inactive_glyph = QColor("#AFC3D4")

        if self._active:
            for index, delay in enumerate((0.0, 0.33, 0.66)):
                t = (self._phase + delay) % 1.0
                ring_radius = radius * (0.88 + 0.22 * t)
                alpha = int(52 * (1.0 - t) * (0.45 + 0.55 * self._level))
                if alpha <= 0:
                    continue
                pen = QPen(QColor(accent.red(), accent.green(), accent.blue(), alpha), 1.4)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(center, ring_radius, ring_radius)

            glow_alpha = int(38 + 70 * self._level)
            glow = QRadialGradient(center, radius * 1.15)
            glow.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), glow_alpha))
            glow.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(center, radius * 1.16, radius * 1.16)

        disc = QRadialGradient(
            center + QPointF(0, -radius * 0.45), radius * 1.9, center
        )
        if self._active:
            disc.setColorAt(0.0, QColor("#133E35"))
            disc.setColorAt(0.55, QColor("#0C241F"))
            disc.setColorAt(1.0, QColor("#08130F"))
            border = QColor(43, 217, 160, 130)
        else:
            disc.setColorAt(0.0, QColor("#152435"))
            disc.setColorAt(0.55, QColor("#0D1722"))
            disc.setColorAt(1.0, QColor("#0A1118"))
            border = QColor("#24384D")

        if self._hover:
            border = QColor(border.red(), border.green(), border.blue(), min(255, border.alpha() + 50))

        painter.setBrush(disc)
        painter.setPen(QPen(border, 1.6))
        painter.drawEllipse(center, radius, radius)

        glyph = accent if self._active else inactive_glyph
        glyph_color = QColor(glyph)
        if not self._active and self._hover:
            glyph_color = QColor("#D6E7F3")

        body_width = radius * 0.34
        body_height = radius * 0.52
        body = QRectF(
            center.x() - body_width / 2.0,
            center.y() - radius * 0.36,
            body_width,
            body_height,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glyph_color)
        painter.drawRoundedRect(body, body_width / 2.0, body_width / 2.0)

        pen = QPen(glyph_color, max(2.0, radius * 0.045))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        arc = QRectF(
            center.x() - radius * 0.30,
            center.y() - radius * 0.12,
            radius * 0.60,
            radius * 0.58,
        )
        painter.drawArc(arc, 205 * 16, 130 * 16)
        painter.drawLine(
            QPointF(center.x(), center.y() + radius * 0.46),
            QPointF(center.x(), center.y() + radius * 0.58),
        )
        painter.drawLine(
            QPointF(center.x() - radius * 0.17, center.y() + radius * 0.58),
            QPointF(center.x() + radius * 0.17, center.y() + radius * 0.58),
        )
        painter.end()


class SliderRow(QWidget):
    """Label + live value + horizontal slider."""

    valueChanged = Signal(int)

    def __init__(
        self,
        label: str,
        minimum: int,
        maximum: int,
        value: int,
        suffix: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._suffix = suffix
        self._minimum = minimum
        self._maximum = maximum

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel(label)
        self.label.setObjectName("sliderLabel")
        self.value_label = QLabel()
        self.value_label.setObjectName("valueLabel")
        header.addWidget(self.label)
        header.addStretch(1)
        header.addWidget(self.value_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self._on_value_changed)

        layout.addLayout(header)
        layout.addWidget(self.slider)
        self._update_label(value)

    def _on_value_changed(self, value: int) -> None:
        self._update_label(value)
        self.valueChanged.emit(value)

    def _update_label(self, value: int) -> None:
        if self._suffix == "%":
            self.value_label.setText(f"{value}%")
        elif self._suffix == " dB":
            self.value_label.setText(f"{value:+d} dB")
        else:
            self.value_label.setText(f"{value}{self._suffix}")

    def value(self) -> int:
        return self.slider.value()

    def set_value(self, value: int) -> None:
        self.slider.setValue(int(round(value)))


def divider() -> QFrame:
    line = QFrame()
    line.setFixedWidth(1)
    line.setStyleSheet("background: #1B2938; border: none;")
    return line
