"""Display enumeration.

On Windows the list comes straight from DXGI, because that is what ffmpeg's
ddagrab (Desktop Duplication) addresses: an adapter index plus an output index
on that adapter. Coordinates are physical pixels. Anything that goes wrong
falls back to Qt's screen list.
"""
from __future__ import annotations

import ctypes
import re
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Display:
    number: int      # Windows display number (\\.\DISPLAY2 -> 2)
    name: str        # device name, e.g. \\.\DISPLAY2
    x: int
    y: int
    width: int
    height: int
    adapter: int     # DXGI adapter index
    output: int      # DXGI output index on that adapter
    primary: bool

    @property
    def label(self) -> str:
        return f"Display {self.number}"

    @property
    def resolution(self) -> str:
        return f"{self.width} × {self.height}"


def list_displays() -> list[Display]:
    displays: list[Display] = []
    if sys.platform == "win32":
        try:
            displays = _dxgi_displays()
        except Exception:  # noqa: BLE001 - any COM/ctypes failure -> Qt fallback
            displays = []
    if not displays:
        displays = _qt_displays()
    return sorted(displays, key=lambda d: (d.x, d.y))


# --------------------------------------------------------------------- DXGI

def _dxgi_displays() -> list[Display]:
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort),
                    ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]

    class OutputDesc(ctypes.Structure):  # DXGI_OUTPUT_DESC
        _fields_ = [("DeviceName", ctypes.c_wchar * 32),
                    ("DesktopCoordinates", wintypes.RECT),
                    ("AttachedToDesktop", wintypes.BOOL),
                    ("Rotation", ctypes.c_uint),
                    ("Monitor", ctypes.c_void_p)]

    def call(ptr: ctypes.c_void_p, index: int, *args, argtypes=()):
        """Call COM method `index` of the interface at `ptr`; returns HRESULT."""
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[index])
        return fn(ptr, *args)

    def release(ptr: ctypes.c_void_p) -> None:
        call(ptr, 2)  # IUnknown::Release

    # IID_IDXGIFactory1 {770aae78-f26f-4dba-a829-253c83d1b387}
    iid = GUID(0x770AAE78, 0xF26F, 0x4DBA,
               (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
    dxgi = ctypes.WinDLL("dxgi")
    dxgi.CreateDXGIFactory1.restype = ctypes.c_long
    dxgi.CreateDXGIFactory1.argtypes = [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]

    factory = ctypes.c_void_p()
    if dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0:
        return []

    out: list[Display] = []
    pp = ctypes.POINTER(ctypes.c_void_p)
    try:
        a = 0
        while True:
            adapter = ctypes.c_void_p()
            # IDXGIFactory1::EnumAdapters1 (vtable slot 12)
            if call(factory, 12, a, ctypes.byref(adapter), argtypes=(ctypes.c_uint, pp)) != 0:
                break
            try:
                o = 0
                while True:
                    output = ctypes.c_void_p()
                    # IDXGIAdapter::EnumOutputs (slot 7)
                    if call(adapter, 7, o, ctypes.byref(output),
                            argtypes=(ctypes.c_uint, pp)) != 0:
                        break
                    try:
                        desc = OutputDesc()
                        # IDXGIOutput::GetDesc (slot 7)
                        hr = call(output, 7, ctypes.byref(desc),
                                  argtypes=(ctypes.POINTER(OutputDesc),))
                        if hr == 0 and desc.AttachedToDesktop:
                            r = desc.DesktopCoordinates
                            m = re.search(r"(\d+)$", desc.DeviceName)
                            out.append(Display(
                                number=int(m.group(1)) if m else len(out) + 1,
                                name=desc.DeviceName,
                                x=r.left, y=r.top,
                                width=r.right - r.left, height=r.bottom - r.top,
                                adapter=a, output=o,
                                primary=(r.left == 0 and r.top == 0),
                            ))
                    finally:
                        release(output)
                    o += 1
            finally:
                release(adapter)
            a += 1
    finally:
        release(factory)
    return out


# ----------------------------------------------------------------------- Qt

def _qt_displays() -> list[Display]:
    from PySide6.QtGui import QGuiApplication

    primary = QGuiApplication.primaryScreen()
    out = []
    for i, s in enumerate(QGuiApplication.screens()):
        g, dpr = s.geometry(), s.devicePixelRatio()
        m = re.search(r"(\d+)$", s.name())
        out.append(Display(
            number=int(m.group(1)) if m else i + 1,
            name=s.name(),
            x=g.x(), y=g.y(),
            width=round(g.width() * dpr), height=round(g.height() * dpr),
            adapter=0, output=i,
            primary=(s is primary),
        ))
    return out


def qt_screen_for(display: Display):
    """Best-effort match of a Display to a QScreen (used for thumbnails)."""
    from PySide6.QtGui import QGuiApplication

    screens = QGuiApplication.screens()
    for s in screens:
        if s.name() == display.name:
            return s
    for s in screens:
        g, dpr = s.geometry(), s.devicePixelRatio()
        if (abs(g.width() * dpr - display.width) <= 2
                and abs(g.height() * dpr - display.height) <= 2
                and (g.x() == 0 and g.y() == 0) == display.primary):
            return s
    return None
