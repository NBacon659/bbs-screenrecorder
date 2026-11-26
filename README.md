# BBS-ScreenRecorder

Minimal, watermark-free screen recorder for Windows. Pick a display, press record.
Recordings land in `D:\BBS-ScreenRecorder` as `BBS_<date>_<time>.mp4`.

## Run
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m bbs_recorder
```
Use `pythonw -m bbs_recorder` to launch without a console window.

## How it captures
- **Capture:** ffmpeg `ddagrab` (Windows Desktop Duplication API) at native resolution,
  cursor included. Falls back to `gdigrab` automatically if Desktop Duplication is refused.
- **Encode:** H.264, constant-quality. The first encoder that actually works on this machine
  is used: NVENC → AMF → Quick Sync → x264 (CPU). The active one is shown under the timer.
- **Quality:** Standard / High / Max = quantizer 23 / 18 / 14. High is visually lossless
  for screen content; Max is for footage you'll re-edit heavily.
- **Colour:** BT.709, limited range, 4:2:0, tagged — plays identically in browsers, Discord,
  and editors.
- **Crash safety:** written as MKV while recording, remuxed to MP4 (no re-encode) on stop.
  If the app or PC dies mid-recording, the `.mkv` in the output folder is still playable.
- The recorder window is hidden from capture while recording (and for the instant a snapshot
  is taken), so it never appears in its own output. Idle, it can be screenshotted normally.

## Snapshots
**Snapshot** saves a full-resolution PNG of the selected display to
`D:\BBS-ScreenRecorder\Snapshots`. It works while idle and while recording.

ffmpeg comes from the `imageio-ffmpeg` package. To use a different build, put it on `PATH`
or at `bin\ffmpeg.exe`; a build with `ddagrab` is preferred over one without.

## Layout
| File | Role |
|---|---|
| `bbs_recorder/displays.py` | Enumerates displays via DXGI (adapter/output index, pixel rect) |
| `bbs_recorder/ffmpeg.py` | Finds ffmpeg, probes capture methods + encoders, builds commands |
| `bbs_recorder/recorder.py` | Runs the capture process, clean stop, MP4 remux |
| `bbs_recorder/ui.py` | PySide6 window |

Not yet: audio, region/window capture, global hotkey.
