"""Liquid Sky video preview player with neutral cinema viewport and frosted glass transport."""

from typing import Any

from PySide6.QtCore import QCoreApplication, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, mono_font
from .common import format_ms


class ScrubTimelineBar(QWidget):
    """Crisp sky-blue scrub bar with optional time-coded shot boundary ticks."""

    seek_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._duration_ms = 0
        self._position_ms = 0
        self._shots: list[dict[str, Any]] = []
        self._dragging = False

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(0, duration_ms)
        self.update()

    def set_position(self, position_ms: int) -> None:
        self._position_ms = max(0, position_ms)
        self.update()

    def set_shots(self, shots: list[dict[str, Any]] | None) -> None:
        self._shots = list(shots or [])
        self.update()

    def _ms_at_x(self, x: float) -> int:
        if self._duration_ms <= 0 or self.width() <= 12:
            return 0
        ratio = max(0.0, min(1.0, (x - 6.0) / (self.width() - 12.0)))
        return int(round(ratio * self._duration_ms))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._duration_ms > 0:
            self._dragging = True
            self.seek_requested.emit(self._ms_at_x(event.position().x()))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._duration_ms > 0:
            self.seek_requested.emit(self._ms_at_x(event.position().x()))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width() - 12
        cy = self.height() / 2.0
        track_h = 6.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#DCE9F7"))
        p.drawRoundedRect(6, cy - track_h / 2, max(1, w), track_h, 3, 3)

        if self._duration_ms > 0 and self._shots:
            p.setPen(QPen(QColor("#D97706"), 1.5))
            for s in self._shots[1:]:
                ms = s.get("start_us", 0) / 1000.0
                sx = 6.0 + max(0.0, min(1.0, ms / self._duration_ms)) * w
                p.drawLine(int(sx), int(cy - 6), int(sx), int(cy + 6))

        ratio = (self._position_ms / self._duration_ms) if self._duration_ms > 0 else 0.0
        ratio = max(0.0, min(1.0, ratio))
        fill_w = ratio * max(0, w)
        if fill_w > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(COLORS["sky_accent"]))
            p.drawRoundedRect(6, cy - track_h / 2, fill_w, track_h, 3, 3)

        kx = 6.0 + fill_w
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor(COLORS["sky_accent"]), 2.2))
        p.drawEllipse(int(kx - 5.5), int(cy - 5.5), 11, 11)
        p.end()


class _VideoFrameViewport(QWidget):
    """Rounded dark cinema frame canvas driven by QVideoSink for zero-flicker compositing."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._frame: QImage | None = None
        self._empty_text = "Select a clip or render to preview"
        self.setMinimumHeight(215)

    def set_frame(self, image: QImage | None) -> None:
        self._frame = image
        self.update()

    def set_empty_text(self, message: str) -> None:
        self._frame = None
        self._empty_text = message
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(0.5, 0.5, max(1, self.width() - 1), max(1, self.height() - 1))
        clip = QPainterPath()
        clip.addRoundedRect(rect, 14, 14)
        p.setClipPath(clip)
        p.fillRect(rect, QColor("#0F172A"))

        if self._frame is not None and not self._frame.isNull():
            iw = self._frame.width()
            ih = self._frame.height()
            if iw > 0 and ih > 0:
                scale = min(self.width() / iw, self.height() / ih)
                dw, dh = iw * scale, ih * scale
                dx = (self.width() - dw) / 2.0
                dy = (self.height() - dh) / 2.0
                p.drawImage(QRectF(dx, dy, dw, dh), self._frame)
        else:
            p.setPen(QColor("#CBD5E1"))
            p.drawText(rect.adjusted(16, 16, -16, -16), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._empty_text)

        p.setClipping(False)
        p.setPen(QPen(QColor(148, 179, 214, 95), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 14, 14)
        p.end()


class VideoPreviewPlayer(QFrame):
    """Hardware-accelerated preview viewport framed in frosted Liquid Sky glass."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("ElevatedGlassCard")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._audio.setVolume(0.85)
        self._player.setAudioOutput(self._audio)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._on_video_frame)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        self._viewport = _VideoFrameViewport(self)
        root.addWidget(self._viewport, 1)

        self._scrub = ScrubTimelineBar()
        self._scrub.seek_requested.connect(self._player.setPosition)
        root.addWidget(self._scrub)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)

        self._play_btn = QPushButton()
        self._play_btn.setObjectName("PrimaryPill")
        self._play_btn.setIcon(svg_icon("play", "#FFFFFF", 14))
        self._play_btn.setFixedSize(38, 32)
        self._play_btn.setToolTip("Play / Pause (Space)")
        self._play_btn.setEnabled(False)
        self._play_btn.clicked.connect(self.toggle_play)
        ctrl.addWidget(self._play_btn)

        self._mute_btn = QPushButton()
        self._mute_btn.setIcon(svg_icon("volume", COLORS["ink_secondary"], 15))
        self._mute_btn.setFixedSize(36, 32)
        self._mute_btn.setToolTip("Mute / Unmute (M)")
        self._mute_btn.clicked.connect(self.toggle_mute)
        ctrl.addWidget(self._mute_btn)

        self._time_lbl = QLabel("00:00.0 / 00:00.0")
        self._time_lbl.setFont(mono_font(9))
        self._time_lbl.setStyleSheet(f"color: {COLORS['ink_primary']};")
        ctrl.addWidget(self._time_lbl)

        ctrl.addStretch(1)

        self._source_badge = QLabel("Ready")
        self._source_badge.setObjectName("CaptionText")
        ctrl.addWidget(self._source_badge)

        root.addLayout(ctrl)

        self._duration_ms = 0
        self._prime_frame = False
        self._player.durationChanged.connect(self._on_duration)
        self._player.positionChanged.connect(self._on_position)
        self._player.playbackStateChanged.connect(self._on_state)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_error)

    def _on_video_frame(self, frame: QVideoFrame) -> None:
        if not frame.isValid():
            return
        img = frame.toImage()
        if not img.isNull():
            self._viewport.set_frame(img)

    def load_media(self, local_path: str, label: str = "", shots: list[dict[str, Any]] | None = None) -> None:
        self._player.stop()
        self._viewport.set_empty_text("Loading video preview...")
        self._scrub.set_shots(shots)
        self._play_btn.setEnabled(True)
        self._source_badge.setText(label or "Ready")
        self._prime_frame = True
        self._player.setSource(QUrl.fromLocalFile(local_path))
        self._player.pause()

    def clear_media(self, message: str = "Select a clip or render to preview") -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        QCoreApplication.processEvents()
        self._viewport.set_empty_text(message)
        self._play_btn.setEnabled(False)
        self._play_btn.setIcon(svg_icon("play", "#FFFFFF", 14))
        self._scrub.set_duration(0)
        self._scrub.set_position(0)
        self._scrub.set_shots(None)
        self._time_lbl.setText("00:00.0 / 00:00.0")
        self._source_badge.setText("Ready")

    def release_handles(self) -> None:
        """Detach video/audio sinks cleanly on shutdown so Windows releases file locks."""
        self.clear_media()
        self._player.setVideoSink(None)
        self._player.setAudioOutput(None)
        QCoreApplication.processEvents()

    def toggle_play(self) -> None:
        if not self._play_btn.isEnabled():
            return
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def toggle_mute(self) -> None:
        muted = not self._audio.isMuted()
        self._audio.setMuted(muted)
        self._mute_btn.setIcon(svg_icon("mute" if muted else "volume", COLORS["ink_secondary"], 15))

    def seek_ms(self, pos_ms: int) -> None:
        if self._duration_ms > 0:
            self._player.setPosition(max(0, min(self._duration_ms, pos_ms)))

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self._prime_frame:
            self._prime_frame = False
            if self._duration_ms > 0:
                self._player.setPosition(min(120, max(1, self._duration_ms // 10)))

    def _on_duration(self, dur_ms: int) -> None:
        self._duration_ms = max(0, dur_ms)
        self._scrub.set_duration(self._duration_ms)
        self._time_lbl.setText(f"{format_ms(self._player.position())} / {format_ms(self._duration_ms)}")

    def _on_position(self, pos_ms: int) -> None:
        self._scrub.set_position(pos_ms)
        self._time_lbl.setText(f"{format_ms(pos_ms)} / {format_ms(self._duration_ms)}")

    def _on_state(self, state: QMediaPlayer.PlaybackState) -> None:
        icon_name = "pause" if state == QMediaPlayer.PlaybackState.PlayingState else "play"
        self._play_btn.setIcon(svg_icon(icon_name, "#FFFFFF", 14))

    def _on_error(self, _err, err_str: str) -> None:
        self.clear_media(f"Preview unavailable: {err_str[:120]}")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space:
            self.toggle_play()
            event.accept()
        elif event.key() == Qt.Key.Key_Left:
            self.seek_ms(self._player.position() - 250)
            event.accept()
        elif event.key() == Qt.Key.Key_Right:
            self.seek_ms(self._player.position() + 250)
            event.accept()
        elif event.key() == Qt.Key.Key_M:
            self.toggle_mute()
            event.accept()
        elif event.key() == Qt.Key.Key_0:
            self.seek_ms(0)
            event.accept()
        else:
            super().keyPressEvent(event)
