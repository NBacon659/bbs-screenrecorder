"""Main window."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QGuiApplication, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFrame,
                               QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from . import ffmpeg
from .displays import Display, list_displays, qt_screen_for
from .recorder import Recorder

OUTPUT_DIR = Path(r"D:\BBS-ScreenRecorder") if sys.platform == "win32" \
    else Path.home() / "BBS-ScreenRecorder"
SNAPSHOT_DIR_NAME = "Snapshots"

# Palette. State is carried on a blue/orange axis (never red/green) and always
# doubled by shape and text.
BG, SURFACE, BORDER = "#0f1115", "#181b22", "#272b35"
TEXT, MUTED = "#e7e9ee", "#868c9c"
BLUE, ORANGE = "#4c9aff", "#ff9f1c"

STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI', 'Inter', sans-serif;
          font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#caption {{ color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#status {{ color: {MUTED}; }}
QLabel#timer {{ font-size: 34px; font-weight: 300; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#card[selected="true"] {{ border: 2px solid {BLUE}; }}
QFrame#card QLabel#cardTitle {{ font-weight: 600; }}
QFrame#card QLabel#cardSub {{ color: {MUTED}; font-size: 12px; }}
QPushButton#seg {{ background: {SURFACE}; color: {MUTED}; border: 1px solid {BORDER};
                   padding: 6px 0; min-width: 70px; }}
QPushButton#seg:checked {{ background: {BLUE}; color: #0b1220; border-color: {BLUE};
                           font-weight: 600; }}
QPushButton#seg:disabled {{ color: #555b6b; }}
QPushButton#seg:checked:disabled {{ background: #2c3b55; color: {MUTED}; border-color: #2c3b55; }}
QPushButton#seg[pos="first"] {{ border-top-left-radius: 7px; border-bottom-left-radius: 7px; }}
QPushButton#seg[pos="last"] {{ border-top-right-radius: 7px; border-bottom-right-radius: 7px; }}
QPushButton#link {{ background: transparent; border: none; color: {MUTED}; text-align: left;
                    padding: 0; }}
QPushButton#link:hover {{ color: {BLUE}; }}
QPushButton#ghost {{ background: transparent; color: {TEXT}; border: 1px solid {BORDER};
                     border-radius: 7px; padding: 6px 14px; }}
QPushButton#ghost:hover {{ border-color: {BLUE}; color: {BLUE}; }}
QPushButton#ghost:disabled {{ color: #555b6b; }}
"""


def _fmt_time(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _fmt_size(n: int) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def app_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(SURFACE))
    p.drawRoundedRect(2, 2, 60, 60, 14, 14)
    p.setBrush(QColor(ORANGE))
    p.drawEllipse(18, 18, 28, 28)
    p.end()
    return QIcon(pm)


class DisplayCard(QFrame):
    clicked = Signal(object)

    THUMB_H = 112

    def __init__(self, display: Display):
        super().__init__()
        self.display = display
        self.setObjectName("card")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.thumb = QLabel(alignment=Qt.AlignCenter)
        self.thumb.setFixedHeight(self.THUMB_H)
        title = QLabel(display.label + ("  ·  Primary" if display.primary else ""))
        title.setObjectName("cardTitle")
        sub = QLabel(display.resolution)
        sub.setObjectName("cardSub")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(2)
        lay.addWidget(self.thumb)
        lay.addSpacing(6)
        lay.addWidget(title)
        lay.addWidget(sub)

    def set_selected(self, on: bool) -> None:
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def refresh_thumbnail(self) -> None:
        screen = qt_screen_for(self.display)
        if screen is None:
            return
        shot = screen.grabWindow(0)
        if shot.isNull():
            return
        dpr = self.devicePixelRatioF()
        box = QSize(max(40, self.thumb.width()), self.THUMB_H) * dpr
        scaled = shot.scaled(box, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        rounded = QPixmap(scaled.size())
        rounded.fill(Qt.transparent)
        p = QPainter(rounded)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(rounded.rect()), 6 * dpr, 6 * dpr)
        p.setClipPath(path)
        p.drawPixmap(0, 0, scaled)
        p.end()
        rounded.setDevicePixelRatio(dpr)
        self.thumb.setPixmap(rounded)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit(self.display)


class RecordButton(QAbstractButton):
    """Circle = start, square = stop. Blue idle, orange while recording."""

    def __init__(self):
        super().__init__()
        self.recording = False
        self.setFixedSize(76, 76)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setToolTip("Start recording")

    def set_recording(self, on: bool) -> None:
        self.recording = on
        self.setToolTip("Stop recording" if on else "Start recording")
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            color = QColor("#3a3f4c")
        else:
            color = QColor(ORANGE if self.recording else BLUE)
            if self.underMouse():
                color = color.lighter(112)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        p.setPen(QPen(color, 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(r)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        if self.recording:
            p.drawRoundedRect(QRectF(26, 26, 24, 24), 5, 5)
        else:
            p.drawEllipse(QRectF(16, 16, 44, 44))

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class MainWindow(QWidget):
    probed = Signal(object)   # Capabilities or Exception, from the probe thread

    def __init__(self):
        super().__init__()
        self.setWindowTitle("BBS ScreenRecorder")
        self.setWindowIcon(app_icon())
        self.settings = QSettings("BaconBitsStudio", "BBS-ScreenRecorder")
        self.caps: ffmpeg.Capabilities | None = None
        self.cards: list[DisplayCard] = []
        self.selected: Display | None = None
        self.last_file = ""
        self._note_until = 0.0
        self.recorder = Recorder(OUTPUT_DIR, self)
        self.recorder.started.connect(self._on_started)
        self.recorder.saved.connect(self._on_saved)
        self.recorder.failed.connect(self._on_failed)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(0)

        root.addWidget(self._caption("DISPLAY"))
        root.addSpacing(8)
        self.card_row = QHBoxLayout()
        self.card_row.setSpacing(10)
        root.addLayout(self.card_row)
        root.addSpacing(18)

        opts = QHBoxLayout()
        opts.setSpacing(0)
        fps_col, self.fps_group = self._segmented(
            "FRAME RATE", ["30", "60"], self.settings.value("fps", 1, int))
        q_col, self.q_group = self._segmented(
            "QUALITY", ffmpeg.QUALITY_NAMES, self.settings.value("quality", 1, int))
        opts.addLayout(fps_col)
        opts.addStretch(1)
        opts.addLayout(q_col)
        root.addLayout(opts)
        root.addSpacing(22)

        self.button = RecordButton()
        self.button.setEnabled(False)
        self.button.clicked.connect(self._toggle)
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setObjectName("timer")
        mono = QFont("Cascadia Mono")
        mono.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "monospace"])
        mono.setPixelSize(34)
        mono.setWeight(QFont.Light)
        self.timer_label.setFont(mono)
        self.status = QLabel("Checking encoders…")
        self.status.setObjectName("status")
        info = QVBoxLayout()
        info.setSpacing(0)
        info.addStretch(1)
        info.addWidget(self.timer_label)
        info.addWidget(self.status)
        info.addStretch(1)
        rec = QHBoxLayout()
        rec.setSpacing(18)
        rec.addWidget(self.button)
        rec.addLayout(info, 1)
        root.addLayout(rec)
        root.addSpacing(16)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {BORDER};")
        root.addWidget(line)
        root.addSpacing(10)
        self.link = QPushButton(str(OUTPUT_DIR))
        self.link.setObjectName("link")
        self.link.setCursor(QCursor(Qt.PointingHandCursor))
        self.link.setToolTip("Open in Explorer")
        self.link.clicked.connect(self._open_output)
        self.snap_button = QPushButton("Snapshot")
        self.snap_button.setObjectName("ghost")
        self.snap_button.setCursor(QCursor(Qt.PointingHandCursor))
        self.snap_button.setToolTip("Save a PNG of the selected display")
        self.snap_button.clicked.connect(self._snapshot)
        foot = QHBoxLayout()
        foot.addWidget(self.link, 1)
        foot.addWidget(self.snap_button)
        root.addLayout(foot)

        self.setFixedWidth(470)
        self._build_cards()

        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _s: QTimer.singleShot(500, self._build_cards))
        app.screenRemoved.connect(lambda _s: QTimer.singleShot(500, self._build_cards))

        self.tick = QTimer(self, interval=250)
        self.tick.timeout.connect(self._update_readout)
        self.thumb_timer = QTimer(self, interval=2500)
        self.thumb_timer.timeout.connect(self._refresh_thumbs)
        self.thumb_timer.start()

        self.probed.connect(self._on_probed)
        threading.Thread(target=self._probe, daemon=True).start()

    # ---------------------------------------------------------- building
    @staticmethod
    def _caption(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("caption")
        return lab

    def _segmented(self, caption: str, labels: list[str], checked: int):
        group = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(0)
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(QCursor(Qt.PointingHandCursor))
            b.setProperty("pos", "first" if i == 0 else "last" if i == len(labels) - 1 else "mid")
            group.addButton(b, i)
            row.addWidget(b)
        (group.button(checked) or group.button(0)).setChecked(True)
        col = QVBoxLayout()
        col.setSpacing(8)
        col.addWidget(self._caption(caption))
        col.addLayout(row)
        return col, group

    def _build_cards(self) -> None:
        if self.recorder.state != "idle":
            return
        while self.card_row.count():
            w = self.card_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        displays = list_displays()
        self.cards = []
        for d in displays:
            card = DisplayCard(d)
            card.clicked.connect(self._select)
            self.card_row.addWidget(card, 1)
            self.cards.append(card)
        wanted = self.settings.value("display", "", str)
        pick = next((d for d in displays if d.name == wanted), None) \
            or next((d for d in displays if d.primary), None) \
            or (displays[0] if displays else None)
        self._select(pick, remember=False)
        self.adjustSize()
        QTimer.singleShot(50, self._refresh_thumbs)

    def _select(self, display: Display | None, remember: bool = True) -> None:
        self.selected = display
        for c in self.cards:
            c.set_selected(c.display == display)
        if display and remember:
            self.settings.setValue("display", display.name)
        self._idle_status()

    def _refresh_thumbs(self) -> None:
        if self.recorder.state == "idle" and self.isVisible() and not self.isMinimized():
            for c in self.cards:
                c.refresh_thumbnail()

    # ------------------------------------------------------------ probing
    def _probe(self) -> None:
        try:
            self.probed.emit(ffmpeg.probe())
        except Exception as e:  # noqa: BLE001
            self.probed.emit(e)

    def _on_probed(self, result) -> None:
        if isinstance(result, Exception):
            self.status.setText(str(result))
            return
        self.caps = result
        self.button.setEnabled(True)
        self._idle_status()

    def _idle_status(self) -> None:
        if self.recorder.state != "idle" or not self.caps:
            return
        if not self.selected:
            self.status.setText("No display found")
        else:
            self.status.setText(f"Ready  ·  {self.caps.encoder_label}")

    # ---------------------------------------------------------- recording
    def _toggle(self) -> None:
        if self.recorder.state == "recording":
            self.button.setEnabled(False)
            self.status.setText("Saving…")
            self.recorder.stop()
        elif self.recorder.state == "idle" and self.caps and self.selected:
            fps = 60 if self.fps_group.checkedId() == 1 else 30
            self.settings.setValue("fps", self.fps_group.checkedId())
            self.settings.setValue("quality", self.q_group.checkedId())
            self._set_controls_enabled(False)
            self._set_capture_excluded(True)
            self.status.setText("Starting…")
            self.recorder.start(self.caps, self.selected, fps, self.q_group.checkedId())

    def _set_controls_enabled(self, on: bool) -> None:
        for c in self.cards:
            c.setEnabled(on)
        for g in (self.fps_group, self.q_group):
            for b in g.buttons():
                b.setEnabled(on)

    def _on_started(self) -> None:
        self.button.set_recording(True)
        self.timer_label.setStyleSheet(f"color: {ORANGE};")
        self.tick.start()
        self._update_readout()

    def _update_readout(self) -> None:
        if self.recorder.state != "recording":
            return
        self.timer_label.setText(_fmt_time(self.recorder.elapsed_ms()))
        if datetime.now().timestamp() < self._note_until:
            return
        self.status.setText(f"Recording {self.selected.label}  ·  "
                            f"{_fmt_size(self.recorder.bytes_written())}")

    def _reset(self) -> None:
        self.tick.stop()
        self.button.set_recording(False)
        self.button.setEnabled(self.caps is not None)
        self.timer_label.setStyleSheet("")
        self.timer_label.setText("00:00:00")
        self._set_controls_enabled(True)
        self._set_capture_excluded(False)

    def _on_saved(self, path: str) -> None:
        self._reset()
        self.last_file = path
        self._note_until = 0.0
        self.status.setText(f"Saved {os.path.basename(path)}  ·  "
                            f"{_fmt_size(os.path.getsize(path))}")
        self.link.setToolTip("Show the last recording in Explorer")

    def _on_failed(self, message: str) -> None:
        self._reset()
        self.status.setText(message)
        self.status.setToolTip(message)

    # ----------------------------------------------------------- snapshot
    def _snapshot(self) -> None:
        if not self.selected or self.recorder.state == "saving":
            return
        self.snap_button.setEnabled(False)
        if self.recorder.state == "recording":
            self._take_snapshot()            # window is already hidden from capture
        else:
            # Hide this window from capture for a moment so the snapshot is of the
            # display, not of the recorder. The compositor needs a few frames.
            self._set_capture_excluded(True)
            QTimer.singleShot(200, self._take_snapshot)

    def _take_snapshot(self) -> None:
        try:
            screen = qt_screen_for(self.selected) if self.selected else None
            shot = screen.grabWindow(0) if screen else QPixmap()
            if shot.isNull():
                self._note("Snapshot failed: couldn't read that display.")
                return
            folder = self.recorder.output_dir / SNAPSHOT_DIR_NAME
            folder.mkdir(parents=True, exist_ok=True)
            stem = "BBS_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            path, n = folder / f"{stem}.png", 1
            while path.exists():
                n += 1
                path = folder / f"{stem}_{n}.png"
            if not shot.toImage().save(str(path), "PNG"):
                self._note(f"Snapshot failed: couldn't write to {folder}.")
                return
            self.last_file = str(path)
            self.link.setToolTip("Show the last saved file in Explorer")
            self._note(f"Snapshot saved  ·  {path.name}")
        except OSError as e:
            self._note(f"Snapshot failed: {e}")
        finally:
            if self.recorder.state == "idle":
                self._set_capture_excluded(False)
            self.snap_button.setEnabled(True)

    def _note(self, text: str) -> None:
        """Status message; while recording the live readout takes over again shortly."""
        self.status.setText(text)
        self.status.setToolTip(text)
        self._note_until = datetime.now().timestamp() + 3

    def _open_output(self) -> None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            if self.last_file and os.path.exists(self.last_file):
                subprocess.Popen(["explorer", "/select,", self.last_file])
            else:
                os.startfile(OUTPUT_DIR)  # noqa: S606

    # -------------------------------------------------------------- window
    def showEvent(self, e):
        super().showEvent(e)
        if sys.platform == "win32":
            try:  # dark title bar
                on = ctypes.c_int(1)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    int(self.winId()), 20, ctypes.byref(on), ctypes.sizeof(on))
            except Exception:  # noqa: BLE001
                pass

    def _set_capture_excluded(self, on: bool) -> None:
        """Hide this window from screen capture (Windows 10 2004+).

        On only while recording or taking a snapshot, so the window never lands in
        its own output but can still be screenshotted while idle.
        """
        if sys.platform != "win32":
            return
        try:
            ctypes.windll.user32.SetWindowDisplayAffinity(
                int(self.winId()), 0x11 if on else 0x0)   # WDA_EXCLUDEFROMCAPTURE / WDA_NONE
        except Exception:  # noqa: BLE001
            pass

    def closeEvent(self, e):
        if self.recorder.state != "idle":
            self.status.setText("Saving…")
            QApplication.processEvents()
            self.recorder.stop_blocking()
        e.accept()


def main() -> int:
    if sys.platform == "win32":
        try:  # own taskbar identity instead of python.exe's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "BaconBitsStudio.BBSScreenRecorder")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    return app.exec()
