"""Recording session: runs ffmpeg, stops it cleanly, remuxes to MP4.

Video is written to MKV while recording (an MKV survives a crash or power loss;
an MP4 does not) and is remuxed to MP4 without re-encoding when you stop.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QProcess, QTimer, Signal

from .displays import Display
from .ffmpeg import Capabilities, capture_command, remux_command

_FALLBACK_WINDOW_MS = 4000   # a capture that dies this fast never really started
_STOP_TIMEOUT_MS = 8000


class Recorder(QObject):
    started = Signal()
    saved = Signal(str)       # final file path
    failed = Signal(str)      # readable error

    def __init__(self, output_dir: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.output_dir = output_dir
        self.state = "idle"   # idle | recording | saving
        self._caps: Capabilities | None = None
        self._proc: QProcess | None = None
        self._remux: QProcess | None = None
        self._clock = QElapsedTimer()
        self._stderr = ""
        self._stopping = False
        self._backends: list[str] = []
        self._job: tuple[Display, int, int] | None = None
        self._mkv = ""
        self._kill_timer = QTimer(self, singleShot=True, interval=_STOP_TIMEOUT_MS)
        self._kill_timer.timeout.connect(self._force_stop)

    # ------------------------------------------------------------ queries
    def elapsed_ms(self) -> int:
        return self._clock.elapsed() if self.state == "recording" else 0

    def bytes_written(self) -> int:
        try:
            return os.path.getsize(self._mkv)
        except OSError:
            return 0

    # ------------------------------------------------------------ control
    def start(self, caps: Capabilities, display: Display, fps: int, quality: int) -> None:
        if self.state != "idle":
            return
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.failed.emit(f"Can't create {self.output_dir}: {e}")
            return
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self._mkv = str(self.output_dir / f"BBS_{stamp}.mkv")
        self._caps = caps
        self._job = (display, fps, quality)
        self._backends = list(caps.backends)
        self._stopping = False
        self.state = "recording"
        self._launch()

    def stop(self) -> None:
        if self.state != "recording" or not self._proc:
            return
        self._stopping = True
        self.state = "saving"
        self._proc.write(b"q")           # ffmpeg's own "finish the file and quit"
        self._proc.closeWriteChannel()
        self._kill_timer.start()

    def stop_blocking(self, timeout_ms: int = 15000) -> None:
        """Used on app exit: finish the file before the process goes away."""
        self.stop()
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._proc.waitForFinished(timeout_ms)
        if self._remux and self._remux.state() != QProcess.NotRunning:
            self._remux.waitForFinished(timeout_ms)

    # ----------------------------------------------------------- internals
    def _launch(self) -> None:
        display, fps, quality = self._job
        backend = self._backends.pop(0)
        cmd = capture_command(self._caps, backend, display, fps, quality, self._mkv)
        self._stderr = ""
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.SeparateChannels)
        p.readyReadStandardError.connect(self._drain)
        p.started.connect(self._on_started)
        p.finished.connect(self._on_finished)
        p.errorOccurred.connect(self._on_error)
        self._proc = p
        p.start(cmd[0], cmd[1:])

    def _drain(self) -> None:
        if self._proc:
            chunk = bytes(self._proc.readAllStandardError()).decode("utf-8", "replace")
            self._stderr = (self._stderr + chunk)[-4000:]

    def _on_started(self) -> None:
        self._clock.start()
        self.started.emit()

    def _on_error(self, err: QProcess.ProcessError) -> None:
        if err == QProcess.FailedToStart:
            self.state = "idle"
            self.failed.emit("Couldn't start ffmpeg.")

    def _force_stop(self) -> None:
        if self._proc and self._proc.state() != QProcess.NotRunning:
            self._proc.kill()

    def _on_finished(self, _code: int, _status: QProcess.ExitStatus) -> None:
        self._kill_timer.stop()
        self._drain()
        if self._stopping:
            self._finalize()
            return
        # ffmpeg exited on its own.
        if self._clock.elapsed() < _FALLBACK_WINDOW_MS and self._backends:
            self._launch()               # e.g. ddagrab refused -> try gdigrab
            return
        if self.bytes_written() > 0 and self._clock.elapsed() >= _FALLBACK_WINDOW_MS:
            self.state = "saving"
            self._finalize()             # salvage what was captured
            return
        self.state = "idle"
        self._remove(self._mkv)
        self.failed.emit(self._last_error() or "Capture stopped unexpectedly.")

    def _finalize(self) -> None:
        if self.bytes_written() == 0:
            self.state = "idle"
            self._remove(self._mkv)
            self.failed.emit(self._last_error() or "Nothing was recorded.")
            return
        mp4 = self._mkv[:-4] + ".mp4"
        cmd = remux_command(self._caps, self._mkv, mp4)
        r = QProcess(self)
        r.finished.connect(lambda code, _s, mp4=mp4: self._on_remuxed(code, mp4))
        self._remux = r
        r.start(cmd[0], cmd[1:])

    def _on_remuxed(self, code: int, mp4: str) -> None:
        self.state = "idle"
        if code == 0 and os.path.exists(mp4) and os.path.getsize(mp4) > 0:
            self._remove(self._mkv)
            self.saved.emit(mp4)
        else:
            self._remove(mp4)
            self.saved.emit(self._mkv)   # the MKV is still a complete, playable file

    def _last_error(self) -> str:
        lines = [ln.strip() for ln in self._stderr.splitlines() if ln.strip()]
        return lines[-1][:200] if lines else ""

    @staticmethod
    def _remove(path: str) -> None:
        try:
            os.remove(path)
        except OSError:
            pass
