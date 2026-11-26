"""Locating ffmpeg, probing what it can do, and building capture commands."""
from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .displays import Display

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW

QUALITY_NAMES = ["Standard", "High", "Max"]

# name, label, args(quality index) — tried in order; first one that really encodes wins.
# Quantizer per quality level: lower = better. "High" is visually lossless for screen content.
_QP = [23, 18, 14]

ENCODERS = [
    ("h264_nvenc", "NVENC H.264", lambda q: [
        "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq",
        "-rc", "constqp", "-qp", str(_QP[q]), "-profile:v", "high"]),
    ("h264_amf", "AMF H.264", lambda q: [
        "-c:v", "h264_amf", "-usage", "transcoding", "-quality", "quality",
        "-rc", "cqp", "-qp_i", str(_QP[q]), "-qp_p", str(_QP[q]), "-qp_b", str(_QP[q])]),
    ("h264_qsv", "Quick Sync H.264", lambda q: [
        "-c:v", "h264_qsv", "-preset", "medium", "-global_quality", str(_QP[q])]),
    ("libx264", "x264 (CPU)", lambda q: [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(_QP[q]), "-profile:v", "high"]),
]


@dataclass
class Capabilities:
    ffmpeg: str
    backends: list[str]        # capture methods available, best first
    encoder: str               # key into ENCODERS
    encoder_label: str


def _run(cmd: list[str], timeout: float = 20) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)


def _candidates() -> list[str]:
    found: list[str] = []
    local = Path(__file__).resolve().parent.parent / "bin" / "ffmpeg.exe"
    if local.exists():
        found.append(str(local))
    on_path = shutil.which("ffmpeg")
    if on_path:
        found.append(on_path)
    try:
        import imageio_ffmpeg
        found.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001
        pass
    return list(dict.fromkeys(found))


def probe() -> Capabilities:
    """Pick an ffmpeg build and find the best working capture method + encoder.

    Raises RuntimeError with a readable message if nothing usable is found.
    """
    candidates = _candidates()
    if not candidates:
        raise RuntimeError("ffmpeg not found. Run: pip install -r requirements.txt")

    chosen, backends = None, []
    for exe in candidates:
        try:
            filters = _run([exe, "-hide_banner", "-filters"]).stdout
            devices = _run([exe, "-hide_banner", "-devices"]).stdout
        except Exception:  # noqa: BLE001
            continue
        b = []
        if " ddagrab " in filters:
            b.append("ddagrab")
        if " gdigrab " in devices:
            b.append("gdigrab")
        if sys.platform != "win32":
            b = ["testsrc"]            # dev-only stand-in so the app runs off Windows
        if chosen is None or ("ddagrab" in b and "ddagrab" not in backends):
            chosen, backends = exe, b
        if "ddagrab" in backends:
            break
    if chosen is None or not backends:
        raise RuntimeError("No ffmpeg build with screen capture support was found.")

    for key, label, args in ENCODERS:
        try:
            r = _run([chosen, "-hide_banner", "-loglevel", "error",
                      "-f", "lavfi", "-i", "color=c=black:s=640x360:r=30",
                      "-frames:v", "5", "-vf", "format=yuv420p",
                      *args(1), "-f", "null", "-"])
        except Exception:  # noqa: BLE001
            continue
        if r.returncode == 0:
            return Capabilities(chosen, backends, key, label)
    raise RuntimeError("ffmpeg has no working H.264 encoder.")


def _encoder_args(encoder: str, quality: int) -> list[str]:
    for key, _label, args in ENCODERS:
        if key == encoder:
            return args(quality)
    raise KeyError(encoder)


# BGRA desktop -> even dimensions, BT.709 limited-range 4:2:0. Tagging the stream
# to match keeps colours identical in every player/editor.
_CONVERT = ("scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,"
            "format=yuv420p")
_COLOR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-color_range", "tv"]


def capture_command(caps: Capabilities, backend: str, display: Display,
                    fps: int, quality: int, out_path: str) -> list[str]:
    cmd = [caps.ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]

    if backend == "ddagrab":
        # Desktop Duplication API: GPU-side capture, exact frames, cursor included.
        if display.adapter:
            cmd += ["-init_hw_device", f"d3d11va=dd:{display.adapter}",
                    "-filter_hw_device", "dd"]
        graph = (f"ddagrab=output_idx={display.output}:framerate={fps}:draw_mouse=1,"
                 f"hwdownload,format=bgra,{_CONVERT}[v]")
        cmd += ["-filter_complex", graph, "-map", "[v]"]
    elif backend == "gdigrab":
        cmd += ["-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", "1",
                "-offset_x", str(display.x), "-offset_y", str(display.y),
                "-video_size", f"{display.width}x{display.height}",
                "-i", "desktop", "-vf", _CONVERT]
    elif backend == "testsrc":
        cmd += ["-re", "-f", "lavfi", "-i",
                f"testsrc2=s={display.width}x{display.height}:r={fps},format=bgra",
                "-vf", _CONVERT]
    else:
        raise ValueError(backend)

    cmd += _encoder_args(caps.encoder, quality)
    cmd += ["-g", str(fps * 2), *_COLOR_TAGS, out_path]
    return cmd


def remux_command(caps: Capabilities, src: str, dst: str) -> list[str]:
    return [caps.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", src, "-c", "copy", "-movflags", "+faststart", dst]
