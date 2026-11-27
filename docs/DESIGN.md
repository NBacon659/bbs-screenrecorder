# BBS-ScreenRecorder: Design

Status: agreed design, written 2026-11-25 from a design interview with the owner.
This document is the single authority for what this recorder is. If code and this
document disagree, one of them is wrong and the owner decides which.

How to read it: sections 1 to 5 apply to everything. Sections 6 to 9 are the
features. Section 10 lists what is not settled. Section 11 is the build order and
is the input to build sessions. Section 12 separates what was measured or read in
documentation from what is only believed.

Words used throughout:

- **Recorded area**: the pixels that end up in the file. Either a whole display or
  a placed region on one display.
- **Late frame**: a gap between consecutive video frames of more than 1.5 times the
  nominal frame interval (more than 25 ms at 60 fps, more than 50 ms at 30 fps).
- **Session file**: the JSON file written beside each recording (section 5.5).
- **Physical pixels**: real display pixels, as DXGI reports them. Qt works in
  logical pixels, which differ from physical ones on a display scaled above 100%.

---

## 1. Product

### What it is

A Windows screen recorder that the owner reaches for every time. It records one
display, or a region of one display, at 30 or 60 fps with hardware H.264, takes
snapshots, and saves to `D:\BBS-ScreenRecorder`. It exists because the owner was
tired of Bandicam watermarks. The GUI is dark and minimalist.

It is growing three capabilities: cropped recording, on-screen reactions fired by
hotkey, and local AI that suggests short clips from a long recording.

### Who it is for

The owner, first. The two things they record:

- **Tabletop RPG sessions.** About 4 hours each. The owner records the whole
  session "from many different devices" and does "a full edit session" afterwards.
  They also want "nice short content" for TikTok, Instagram, Facebook Reels and
  YouTube Shorts.
- **Devlogs.** "I only want to record the app-use, but have other things open
  around it that don't need to be captured."

### What it deliberately is not

- Not a video editor. Editing, vertical reframing and final caption styling happen
  in Premiere.
- Not a streaming tool, and no webcam capture.
- Not a cloud product. No accounts, no telemetry, and no recording, audio or
  transcript ever leaves the machine.
- Not a general effects system. The effects feature is hotkey reactions only.
- No window-tracking capture and no region that moves during a recording.
- No watermarks, ever, in any output.

---

## 2. Constraints that apply to everything

In priority order. When two conflict, the earlier one wins.

1. **Recording quality and frame pacing come first.** No feature may cost frames.
   Every build step that touches capture, the overlay or audio must pass the pacing
   test (section 5.1) before it counts as done.
2. **No watermarks, ever.** Nothing is added to a recording that the owner did not
   put there. Test markers such as the sync flash exist only in a test mode.
3. **The GUI stays minimalist.** The main window keeps its current look: dark, one
   column, few controls. New options go in a settings panel behind a gear icon. A
   new control on the main window needs a reason it cannot live in settings.
4. **Local only for AI and for data.** Session transcripts "cannot go to a cloud
   model". The clipper makes no network calls at all.
5. **The claim matches reality.** The app states what it delivered (frame rate,
   capture method), and never silently falls back to something worse.
6. **Colour stays as it is.** State in the UI is carried on a blue and orange axis,
   never red and green, and is always doubled by shape and text. This is existing
   practice in `ui.py` and continues.

---

## 3. Current architecture (as found on 2026-11-24)

### Stack

- Python 3.12, PySide6 6.12 (Qt 6) for the GUI.
- ffmpeg as a child process does all capture and encoding. The app builds a command
  line and manages the process.
- About 850 lines in four files. No tests. The folder was not a git repository.

| File | Role |
|---|---|
| `bbs_recorder/displays.py` | Lists displays through DXGI with raw COM calls via ctypes. Each `Display` has a DXGI adapter index, an output index on that adapter, and its rectangle in physical pixels. Falls back to Qt's screen list. |
| `bbs_recorder/ffmpeg.py` | Finds an ffmpeg binary, probes capture methods and encoders, builds the capture and remux commands. |
| `bbs_recorder/recorder.py` | `Recorder` (a `QObject`): launches ffmpeg in a `QProcess`, stops it by writing `q` to stdin, remuxes MKV to MP4. States: `idle`, `recording`, `saving`. |
| `bbs_recorder/ui.py` | The window: display cards with live thumbnails, frame-rate and quality segmented controls, record button, timer, status line, snapshot button. Settings via `QSettings`. |

### Capture and encode pipeline

For the chosen display, `capture_command` builds:

```
ddagrab (Desktop Duplication, frames on the GPU)
  -> hwdownload (copy to system memory, BGRA)
  -> scale + format (CPU conversion to BT.709 limited-range 4:2:0, even dimensions)
  -> encoder (first that works: h264_nvenc, h264_amf, h264_qsv, libx264)
  -> MKV
```

- Quality is constant quantizer: Standard 23, High 18, Max 14.
- Keyframe interval is 2 seconds (`-g fps*2`).
- If ffmpeg dies within 4 seconds of starting, `Recorder` retries with the next
  capture method (`gdigrab`). This fallback is silent.
- On stop, MKV is remuxed to MP4 with stream copy and `+faststart`. MKV is used
  while recording because it survives a crash.
- `-loglevel error` is set, so ffmpeg's own drop statistics are not visible.

### ffmpeg binary

`_candidates()` tries `bin\ffmpeg.exe`, then `ffmpeg` on PATH, then the
`imageio-ffmpeg` package. On the owner's machine PATH wins: `D:\ffmpeg\bin\ffmpeg.exe`,
a gyan.dev full build dated 2025-09-25. That build has `ddagrab` (with `video_size`,
`offset_x`, `offset_y`), `gfxcapture` (Windows.Graphics.Capture), `scale_d3d11`, and
NVENC, AMF and QSV encoders. Its devices are `dshow`, `gdigrab`, `lavfi`, `openal`,
`vfwcap`: there is no WASAPI device. The bundled imageio-ffmpeg binary was not tested.

### How the app hides itself from capture

`MainWindow._set_capture_excluded` (`ui.py`) calls the Win32 function
`SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)` (value `0x11`) on the main
window, and `WDA_NONE` to clear it.

- It is set when recording starts and cleared when it ends. It is also set for
  200 ms around an idle snapshot.
- It is per top-level window, and a process can only set it on its own windows.
- The compositor removes the window from every capture path. What is behind the
  window appears in its place. It needs Windows 10 version 2004 or later.
- Measured on this machine: a transparent, topmost, click-through Qt window is
  captured by `ddagrab`, including its half-transparent pixels, blended. After
  `WDA_EXCLUDEFROMCAPTURE` is set on it, it is absent from the capture.

This gives the rule the new features follow:

| Window | Excluded from capture? |
|---|---|
| Main window (while recording or snapshotting) | Yes |
| Settings panel | Yes, while recording |
| Region placement overlay | Not shown during recording |
| Region border | Yes |
| Reactions overlay | **No.** It is meant to be recorded. |

### Snapshots

`_take_snapshot` uses Qt's `QScreen.grabWindow(0)`, a separate path from the video
pipeline, and saves a PNG to `D:\BBS-ScreenRecorder\Snapshots`.

### The owner's machine

Facts that shaped decisions. Code must not hard-code them.

- CPU Intel i7-12700H, 64 GB RAM.
- Two GPUs. DXGI adapter 0 is Intel Iris Xe. Adapter 1 is an NVIDIA RTX 3080
  Laptop GPU with 8 GB of video memory.
- Three 1920x1080 displays, all at 100% scaling:

| Display | Position | Refresh | Adapter / output |
|---|---|---|---|
| Display 1 (primary) | 0, 0 | 144 Hz | Intel, 0 / 0 |
| Display 5 | 1920, 1 | 60 Hz | NVIDIA, 1 / 0 |
| Display 2 | 3840, 1 | 75 Hz | Intel, 0 / 1 |

Note the 1-pixel vertical offset of Displays 5 and 2, and that the displays differ
in refresh rate and in which GPU drives them.

---

## 4. Known defects in the current app

### 4.1 Recordings tagged 60 fps do not deliver 60 fps

The one existing recording (`BBS_2026-11-24_22-27-22.mp4`, 25.8 s) has 1,273 frames:
49.3 fps average. Of 1,272 frame intervals, 256 are double length and 10 are triple.

Ten-second test captures run directly with ffmpeg, 60 fps requested, High quality:

| Test | Delivered fps | Late frames | Longest gap |
|---|---|---|---|
| Current pipeline, Display 1 (Intel, 144 Hz) | 52.1 and 57.3 | 73 and 20 | 133 and 150 ms |
| Current pipeline, Display 2 (Intel, 75 Hz) | 58.6 | 8 | 133 ms |
| Current pipeline, 640x360 region, Display 1 | 54.4 | 48 | 117 ms |
| BGRA download only, no CPU colour conversion, Display 1 | 55.9 | 34 | 150 ms |
| `ddagrab` mapped straight to `h264_qsv`, Display 1 | 55.2 | 47 | 50 ms |
| Current pipeline with libx264, Display 1 | 52.5 | 75 | 34 ms |
| Current pipeline, Display 5 (NVIDIA) | fails to start | | |
| `ddagrab` frames straight into `h264_nvenc`, Display 5 | 59.8 and 59.9 | 2 and 1 | 33 and 34 ms |

What this shows:

- The CPU colour conversion and the encoder are not the cause. A tiny region and a
  different encoder drop as many frames.
- The drops originate in capture on the Intel adapter. The cause is not known. The
  144 Hz display is worst, so a mismatch between capture rate and refresh rate is
  the leading guess. It is unverified.
- Keeping frames on the GPU from capture to NVENC, on the display the NVIDIA GPU
  drives, delivers a near-perfect 60.

Caveats on the measurements: the screen content was whatever happened to be on
screen and mostly still, each test ran once or twice, and other programs were
running. The pacing test tool (section 5.1) replaces these with repeatable numbers.

### 4.2 Display 5 cannot be recorded with the current command

On the NVIDIA-driven display the current command fails with
`h264_nvenc: CreateInputBuffer failed: invalid param (8)`. From reading
`recorder.py`, the app then falls back to `gdigrab` without telling the user. The
fallback was not observed by running the app.

### 4.3 Other gaps

- No audio.
- No global hotkeys. Recording can only be stopped by clicking the window.
- No tests and no version control.
- Which ffmpeg is used depends on what is on PATH.

---

## 5. Foundations the features share

These are not features the owner asked for by name. Each is needed by at least two
of the features, so they are specified once here.

### 5.1 Pacing test and honest reporting

**Pacing test tool.** A script in the repository that records a fixed duration
through the app's own command builder and prints, per display: frames, average fps,
number and percentage of late frames, and longest gap. It reads packet timestamps
with ffprobe.

- The screen must show moving content during the test so results are comparable.
  The tool opens its own animated test window on the display under test.
- Pass thresholds at 60 fps over 60 seconds: average at least 59.5 fps, late frames
  at most 1% of intervals, longest gap at most 50 ms.
- Pass thresholds at 30 fps: average at least 29.8 fps, late frames at most 1%,
  longest gap at most 100 ms.

**Delivered frame rate in the app.** After each recording the status line shows the
measured figure, for example `Saved BBS_....mp4 · 412 MB · 59.9 fps`. If it misses
the threshold the text says so in words, in orange. The figure is also written to
the session file.

**No silent fallback.** The status line names the capture method in use. If the
preferred method fails and another is used, the status says that.

### 5.2 Pipeline per display

The capture pipeline is chosen by which adapter drives the display:

- **Display on the same adapter as the hardware encoder** (Display 5 here): keep
  frames on the GPU from `ddagrab` into the encoder with no download.
- **Display on a different adapter** (Displays 1 and 2 here): the result of the
  investigation in build step 0.5. Until then, the current pipeline.

The output must keep today's colour: BT.709, limited range, 4:2:0, tagged. Whether
the no-download path produces identical colours is unverified (section 10).

### 5.3 Global hotkeys

- Registered with the Win32 `RegisterHotKey` function, with `MOD_NOREPEAT` so a
  held key fires once.
- `RegisterHotKey` reports key presses only, not releases. Anything that needs
  "while held" is out of scope by design.
- Registration fails if another program holds the combination. The settings panel
  shows the failure beside that hotkey.
- Before changing a hotkey, the old one is unregistered explicitly.
- Hotkeys: start/stop recording, snapshot, mark, one per reaction, one per macro.

Rejected: a low-level keyboard hook (`WH_KEYBOARD_LL`). It would give key releases,
but it sees every keystroke on the machine, which is more invasive than this app
needs to be.

### 5.4 Settings panel

A separate small window opened from a gear icon in the main window's footer. Same
palette and style as the main window. Contents, added as the features land:

- Region border colour.
- Audio: system audio on/off, microphone on/off, microphone device.
- Hotkeys.
- Reaction macros.
- Effect sound on/off.

The main window gains only: a region row (section 6), an audio on/off toggle
(section 8), and the gear.

### 5.5 Session file

Every recording gets a JSON file beside it with the same stem:
`BBS_2026-11-25_20-00-00.session.json`. It is the machine-readable record. The owner
asked for reaction data "that's invisible to the human": it lives here, and the
human-readable transcript (section 9) is rendered from it without the raw data.

Contents, versioned with a `"version"` field:

- Video file name, start time, requested fps, delivered fps and pacing figures,
  capture method, encoder, quality.
- Display, and the recorded area rectangle in physical pixels.
- Audio tracks: device names, sample rates, measured offsets and drift.
- `markers`: a list. Each has `t` (seconds from the first video frame), `kind`
  (`reaction`, `macro`, `mark`), and for reactions and macros the emoji, macro name,
  count and mix.
- Later, written by the clipper: transcript segments with word times.

It is written incrementally and flushed after each marker, so a crash loses nothing.

### 5.6 Coordinate rules

- Everything that reaches ffmpeg is in physical pixels.
- A recorded area is stored as a rectangle in virtual-desktop physical pixels and
  converted to display-relative offsets for `ddagrab`.
- Width and height are always even (4:2:0 needs it). Round down.
- Converting between Qt logical pixels and physical pixels uses the device pixel
  ratio of the screen the rectangle is on, never the primary screen's.
- This logic is pure functions in one module, with unit tests, because the owner's
  displays are all at 100% and a scaling bug would not show up by eye.

---

## 6. Feature: cropped recording

### Use cases, in the owner's words

- "Recording ttrpg sessions, doing devlog stuff where I only want to record the
  app-use, but have other things open around it that don't need to be captured."
- "This part of a display, not necessarily spanning across multiple windows."
- "I like camtasia's focus-style here. Basically the rectangle zooms in on that
  indicated area at some typical (16:9, 1:1, portrait/landscape) ratios and records."

Confirmed description: the owner is running a session with the map on one display
and notes and chat around it. They pick 16:9, a box follows the cursor, they size
it, click to place it over the map, and press record. A thin border in their colour
shows what is being captured for the whole session. The file contains only the map,
at the pixels it had on screen.

### Behaviour

**Choosing.** The main window gains a REGION row, a segmented control:
`Full | 16:9 | 9:16 | 1:1 | 4:3`. `Full` is the default and is today's behaviour.
The list of ratios is one constant, easy to extend.

**Placing.** Choosing a ratio opens the placement overlay on the selected display:

1. The display dims. A box in the chosen ratio follows the cursor, centred on it,
   and never leaves the display.
2. The scroll wheel grows and shrinks the box, keeping the ratio, in steps that keep
   both dimensions even. A readout by the box shows its size in physical pixels.
3. The smallest box is 320 pixels on its long side. The largest is the largest box
   of that ratio that fits the display.
4. Click places the box. Esc cancels and returns the control to `Full`.

**Recording.** With a region placed:

- A 2-pixel border in the settings colour (default: the app's orange) is drawn
  around the region, just outside it where there is room. It is click-through and
  excluded from capture. It stays for the whole recording.
- The file's dimensions are exactly the region's. Nothing is scaled.
- Snapshot saves the region, not the whole display.
- The region cannot be changed while recording. The REGION row is disabled like the
  other controls.

**After.** When the recording is saved, the region is cleared and the control
returns to `Full`. The owner said a persistent region "is not necessary".

### Chosen design

- The crop is done by `ddagrab` itself with `video_size`, `offset_x` and `offset_y`,
  on the GPU, before anything else in the pipeline. It reduces work and involves no
  re-encoding. The `gdigrab` path uses its own offset and size options.
- The placement overlay and the border are Qt windows: frameless, topmost,
  transparent. The border is click-through.
- The output is native pixels (option A below).

### Alternatives rejected

| Alternative | Why not |
|---|---|
| Scale every region to a standard size such as 1920x1080 | On a 1080p display a region is always smaller than the screen, so this always enlarges, and enlarged screen text goes soft. The owner wants the result "to look as good as possible". |
| Native pixels with a whole-number enlargement below a minimum size | Can be applied after recording with no loss, so baking it into capture gains nothing. Kept as a possible later export option. |
| A region spanning two displays | `ddagrab` captures one output. The owner's displays differ in refresh rate and in GPU. The owner's use is one part of one display. |
| Capture a window and follow it (`gfxcapture`) | The owner wants a part of a display, not a window. |
| Drag a free-form rectangle | The owner chose fixed ratios with a box that follows the cursor. |
| Crop with an ffmpeg `crop` filter after download | Works, but downloads the whole display first. `ddagrab` cropping is cheaper. |
| Region movable during recording | Owner: it "stays put". Also impossible with a fixed ffmpeg command. |

### Edge cases

- **Multiple monitors.** The box is confined to the display selected in the main
  window. To place on another display, select that display first.
- **DPI scaling.** The box is sized and reported in physical pixels. On a display
  at 150%, a region reported as 1280x720 produces a 1280x720 file.
- **Box at a display edge.** The border is drawn inside the edge where there is no
  room outside. It is excluded from capture, so it does not appear either way.
- **Display unplugged or resolution changed mid-recording.** ffmpeg exits. The
  existing salvage path saves what was captured and the status line says why the
  recording ended. Whether `ddagrab` survives a resolution change is unverified.
- **Fallback to `gdigrab`.** The same region applies. The status line says the
  fallback is in use.
- **Exclusion unavailable (Windows older than 10 version 2004).** The border would
  be recorded. The app then does not draw the border and says so.

### Definition of done

**Test 6-A: ratio region, exact pixels.**

1. Select Display 1. Choose `16:9`.
2. Scroll until the readout says 1280 x 720. Click with the box over a known window.
3. Record 20 seconds at 60 fps, then stop.

Expected: the file is exactly 1280x720. Its content matches what was inside the box
and nothing outside. The border was visible on screen and is absent from the file.
The main window is absent from the file. The pacing figures pass section 5.1. After
saving, the control shows `Full` and the border is gone.

**Test 6-B: scaled display.**

1. Set one display to 150% scaling. Repeat test 6-A on it.

Expected: identical results. The file is 1280x720 and its content matches the box.

**Test 6-C: cancel and limits.**

1. Choose `9:16`, scroll to the largest and smallest sizes, move to every corner.
2. Press Esc.

Expected: the box never leaves the display, the readout is always even numbers, the
long side never goes below 320, and Esc returns the control to `Full`.

**Test 6-D: snapshot.** With a region placed, press Snapshot. Expected: the PNG has
the region's dimensions and content.

---

## 7. Feature: reactions overlay

The owner's original request was a general effects overlay: "pick an effect from a
list, then either drag and drop it onto the recording or fire it at a relative
location while recording." The interview narrowed it to hotkey reactions, because
during a session the owner's hands are on the game.

### Use cases, in the owner's words

- "A player just came up with something very clever, and I smash a reaction, or
  something similar."
- "Animated reaction emojis. Let's go for thumbs up, cry, heart, fire, thumbs down,
  confetti."
- "Appear on screen so I see it as well."
- "Macros for flooding reactions (as if a whole crowd is reacting the same way)
  that can be determined by dialing the ratios of each emoji (ctrl+i shoots off 40%
  thumbs up, 30% fire, 30% hearts, with a pace of 10 emojis/s in succession fired in
  random succession)."

### Behaviour

**The six reactions.** Thumbs up, cry, heart, fire, thumbs down, and fireworks.

**Motion of the five emoji reactions.** In the owner's words: "fade-in, motion up
from bottom, fade-out, tween in size throughout."

- Each starts at the "bottom edge of the display being recorded, or the cropped
  region".
- "They fire in a lane chosen at random, with each vertical lane the width of a
  standard emoji image." The number of lanes is the recorded area's width divided
  by the emoji size, rounded down.
- Starting values, to be tuned by eye with the owner: emoji size is one tenth of the
  recorded area's height, kept between 48 and 128 physical pixels. Life 2.5 seconds.
  Rise of 40% of the area's height. Size grows from 0.8 to 1.2 times over the life.
  Fade in over the first 15%, fade out over the last 30%.

**Fireworks.** The owner: "Burst of particles is fun, like fireworks." Not an emoji.
A burst of coloured particles at a random point in the upper two-thirds of the
recorded area, falling and fading over about 1.5 seconds.

**Firing.** Each reaction has its own hotkey, chosen in settings. One press, one
reaction. Several can be on screen at once.

**Macros.** A macro has a name, a hotkey, a mix (a weight per reaction), a rate in
reactions per second, and a duration in seconds. Pressing its hotkey fires reactions
at that rate for that duration, each chosen at random by the weights. Pressing again
while it runs restarts the duration. Macros are created and edited in settings.

- Example from the owner: Ctrl+I, 40% thumbs up, 30% fire, 30% hearts, 10 per second.
- Duration is a number in the macro because the hotkey system reports presses, not
  releases (section 5.3). Default 3 seconds.
- At most 150 reactions are alive at once. Beyond that, new ones are dropped. The
  cap protects frame pacing.

**When they work.** Reaction and macro hotkeys act only while recording. Settings has
a Test button per reaction and macro that plays it on the selected display without
recording.

**Sound.** The owner: "Effect audio should be a toggled effect." One short sound per
reaction type, off by default, toggled in settings. It plays through the default
output device, so it is in the recording only when system audio is being recorded.
During a macro, sounds are limited to 4 per second.

**Markers.** Every reaction and every macro start writes a marker to the session
file. This is what auto-clipping is built on (section 9).

### Chosen design

A single transparent Qt window covers exactly the recorded area: frameless, topmost,
click-through, no taskbar entry, and **not** excluded from capture. The animations
are painted in it. The capture records it like anything else on screen, so what the
owner sees is what is recorded. Measured on this machine: such a window is captured
by `ddagrab` with correct blending of half-transparent pixels.

- It repaints only while at least one reaction is alive. Idle, it costs nothing.
- It is created when recording starts and destroyed when it stops.
- Sized to the recorded area, so a reaction can never be drawn outside it.
- Artwork: still images from Microsoft's Fluent Emoji set (MIT licence), animated by
  the app. The licence text ships with the app.

### Alternatives rejected

| Alternative | Why not |
|---|---|
| Composite the effect inside ffmpeg | The owner would not see it on screen, and a fixed ffmpeg command cannot take new effects mid-recording. |
| Replace ffmpeg with the app's own capture and compositing | A rewrite of the core, and a risk to frame pacing, for six reactions. |
| Pre-animated emoji files (animated PNG, Lottie) | The owner specified the motion. Still images moved by the app give exactly that, with less to load and decode. |
| Drag and drop onto the recording | Hands are on the game during a session. Hotkeys replaced it. |
| Flood while the key is held | Needs key-release detection, which needs a keyboard hook (section 5.3). |

### A cost the owner accepted knowingly

Reactions are burned into the recording. They cannot be moved or removed in the
edit. The session recordings do go through a full edit. The owner chose to have
them on screen and in the file anyway.

### Edge cases

- **Exclusive fullscreen games.** A topmost window does not appear over a game in
  exclusive fullscreen. Browser-based and windowed applications are fine. Believed,
  not tested.
- **Multiple monitors.** The overlay exists only on the recorded display.
- **DPI scaling.** Sizes are computed in physical pixels and converted for Qt per
  section 5.6, so a reaction is the same size in the file on any display.
- **A reaction crossing the edge of the recorded area.** It is clipped at the
  overlay's edge. With a region, nothing appears outside the border.
- **Display removed mid-recording.** The recording ends by the salvage path and the
  overlay is destroyed with it.
- **Hotkey already taken by another program.** Shown in settings. That reaction has
  no hotkey until the owner picks another.
- **Reaction pressed in the last second of a recording.** It is cut off when the
  recording stops. Its marker is still written.

### Definition of done

**Test 7-A: one reaction.**

1. Record Display 1, full, at 60 fps. Press the heart hotkey once. Stop after 5 s.

Expected: a heart appeared at the bottom edge on screen, rose, grew and faded. The
same is in the file. The session file has one marker of kind `reaction`, emoji
`heart`, at the right time to within 0.1 s. Clicks passed through the overlay to the
windows beneath during the test.

**Test 7-B: region.**

1. Place a 16:9 region. Record. Press each of the six hotkeys. Stop.

Expected: all six appear, start at the region's bottom edge (fireworks in its upper
two-thirds), and nothing is drawn outside the region on screen or in the file.

**Test 7-C: macro and pacing.**

1. Create the owner's example macro: Ctrl+I, 40/30/30 thumbs up/fire/heart, 10 per
   second, 3 seconds.
2. Run the pacing test at 60 fps for 60 seconds, pressing Ctrl+I every 5 seconds.

Expected: about 30 reactions per press, in roughly the stated mix over several
presses, in random lanes. The pacing thresholds in section 5.1 pass. The session
file has one `macro` marker per press with the mix and count.

**Test 7-D: idle cost.** Run the pacing test with the overlay present and no
reactions fired. Expected: figures indistinguishable from a run without the overlay.

---

## 8. Feature: audio

Audio was not on the owner's original list. It entered because the session
recordings need sound and because auto-clipping cannot work without it. The owner:
"Audio should be an option that can be toggled" and "this is precisely why audio is
needed."

### Behaviour

- An AUDIO toggle on the main window, off by default, remembered between runs.
- In settings: system audio on/off, microphone on/off, and which microphone.
- With audio on, the saved MP4 has up to two audio tracks: track 1 system audio
  (everything the machine plays), track 2 microphone. Separate tracks keep the
  owner's voice apart from everyone else's for the edit and for transcription.
- With audio off, the app behaves exactly as today and no audio code runs.

### Sync requirement

The owner asked for "a multithreaded approach for video and audio, with some
communication between them that creates a handshake only when both are provably
in-sync."

The agreed form of that idea: a handshake at the start proves the streams began
together, but over four hours a sound device's clock and the system clock drift
apart. So sync is measured throughout, corrected when the files are joined, and
proved by a test.

**Target: audio and video are within 40 ms of each other at the start and at the end
of a 4-hour recording.**

### Chosen design: record separately against one clock, join at stop

- Video stays in the ffmpeg process, unchanged.
- Each audio stream is captured by its own thread inside the app, through WASAPI
  (the Windows audio API). System audio uses WASAPI loopback mode on the default
  output device. The microphone is captured through WASAPI too, so both carry the
  same kind of timestamp.
- Windows stamps each captured audio packet with a high-resolution clock time (the
  `pu64QPCPosition` value from `IAudioCaptureClient::GetBuffer`, in 100-nanosecond
  units). The app logs these against sample positions.
- Each stream is written to its own lossless file beside the MKV as it is captured.
  The format must survive a crash and must not have a 4 GB limit. A 4-hour stereo
  stream at 48 kHz and 16 bits is about 2.8 GB.
- **Start gate.** On Record, the audio streams start first, then ffmpeg. The app
  shows "recording" and starts the timer only when the first video frame is
  confirmed and every enabled audio stream has delivered packets. The clock time of
  each stream's first sample and of the first video frame go into the session file.
  If a stream has not delivered within 5 seconds, the recording does not start and
  the status line names the stream that failed.
- **Throughout.** The timestamp log gives each stream's true sample rate against the
  system clock. That is the drift measurement.
- **Join at stop.** The existing remux step becomes: copy the video, and add each
  audio stream, shifted by its measured offset and resampled by its measured drift,
  encoded as AAC. The lossless audio files are deleted only after the MP4 is
  verified.
- **Silence.** WASAPI loopback delivers no packets while nothing is playing. Gaps
  are filled with silence according to the timestamps, so the stream's length always
  matches the clock.
- Candidate library for WASAPI capture from Python: PyAudioWPatch. Whether it
  exposes the packet timestamps is not verified (section 10).

**Proving it: the flash-and-click test.** A test mode, never active in a normal
recording. Using the reactions overlay, the app shows a full white frame and plays a
click at the same instant, once near the start and once near the end. A script finds
the white frame and the click in the saved file and prints the gap between them.

### Alternatives rejected

| Alternative | Why not |
|---|---|
| Pipe audio into the same ffmpeg process live | Simplest, but sync then depends on when data arrives through the pipe, which jitters, and a stall in audio can stall video. Video pacing comes first. |
| Record system audio through ffmpeg directly | ffmpeg has no WASAPI input. The feature request has been open since 2021. |
| Install a virtual audio driver for ffmpeg's DirectShow input | Adds a driver install to a simple app, and one such driver has reports of hanging. |
| One mixed audio track | Loses the separation of the owner's voice from the players'. |
| The app owns the whole capture pipeline | A rewrite of the core. |

### Edge cases

- **Output device changes mid-recording** (headphones unplugged, default device
  switched). The loopback stream on the old device ends. The app fills with silence
  from that point, notes the time in the session file and the status line, and the
  recording continues. Following the new default device is an open question.
- **Microphone unplugged mid-recording.** Same: silence from that point, noted.
- **No sound playing at all.** Track 1 is silence of the correct length.
- **Crash or power loss.** The MKV, the lossless audio files and the session file
  remain. Joining them by hand is possible from the session file's offsets. An
  automatic recovery on next launch is an open question.
- **Audio toggled during recording.** Not possible. The toggle is disabled while
  recording, like the other controls.
- **Sample rates.** Each stream is recorded at its device's own rate and converted
  at the join.

### Definition of done

**Test 8-A: tracks.**

1. Turn audio on, with system and microphone both enabled. Play music. Record 30
   seconds while speaking. Stop.

Expected: the MP4 has one video and two audio tracks. Track 1 has the music and not
the voice (when using headphones). Track 2 has the voice. The pacing thresholds pass.

**Test 8-B: sync, short.**

1. Enable the flash-and-click test mode. Record 10 minutes. Run the sync script.

Expected: the gap between flash and click is 40 ms or less at both ends, for both
tracks where the click is audible.

**Test 8-C: sync, long.**

1. Repeat test 8-B for 4 hours.

Expected: 40 ms or less at both ends.

**Test 8-D: silence and device loss.**

1. Record 2 minutes with nothing playing for the first minute. Unplug the
   microphone at 90 seconds.

Expected: both tracks are the same length as the video to within 40 ms. The session
file records the microphone loss. The recording was not interrupted.

**Test 8-E: start gate.** Disable the selected microphone in Windows, then press
Record. Expected: no recording starts, and the status line names the microphone.

**Test 8-F: off means off.** With audio off, record 30 seconds. Expected: no audio
track, no audio files, and pacing figures as before.

---

## 9. Feature: markers and auto-clipping

The owner's original framing: "This one is a question mark. I don't know yet what it
should be, or whether it belongs in this app at all."

### Where it belongs

Split in two.

- **In the recorder:** audio, markers and the session file. Only the recorder is
  present when the moment happens.
- **A separate clipper** in the same repository, run as its own process after a
  recording, never during one. It needs the GPU, and anything competing for the GPU
  during capture puts frame pacing at risk.

The idea that makes this work: when a player does something clever, the owner
"smashes a reaction". Every press is a highlight marker made by a person, at the
moment, with a timestamp. Auto-clipping is built on those first, and on AI second.

### Use cases, in the owner's words

- "Auto-clipping would help me create nice short content that was analyzed by AI
  before being created."
- "A finished short is between 10s and 3mins, posted on tiktok, IG, fb reels, yt
  shorts etc."
- "AI drops, only locally, suggested shorts."
- "Session scripts cannot go to a cloud model."
- Source: "Just the app's recording." Not the other devices' footage.
- Vertical framing: "record the ratio provided, then creating shorts at vertical
  becomes a post-processing process to make sure the right verticals are manually
  reviewed and cropped in premier."
- "Let's have the transcript include reaction moments with some json data that's
  invisible to the human."

Confirmed description: after a 4-hour session the owner runs the clipper on the
recording. Without further input it writes a folder of suggested shorts, each 10
seconds to 3 minutes, in the recorded shape, with captions, plus a readable
transcript that shows where the reactions happened. The owner reviews the
suggestions and reframes the good ones to vertical in Premiere.

### Behaviour

**Mark hotkey.** A hotkey that writes a `mark` marker with no effect on screen, for
moments that deserve a clip but not an emoji.

**Running the clipper.** `python -m bbs_clipper <recording>` from a terminal, and a
"Find clips" entry in the recorder that runs it on the last recording. It refuses to
start while a recording is in progress, and Record is disabled while it runs. It
runs unattended to completion and shows progress in the status line.

**What it does, in order:**

1. **Transcribe.** Extracts the audio and transcribes it on this machine with a
   Whisper-family model (candidate: faster-whisper), with word timings. If there are
   two tracks, each is transcribed and the results merged, labelled `me` for the
   microphone and `others` for system audio.
2. **Write the transcript.** Segments and word timings go into the session file. A
   readable `BBS_....transcript.txt` is rendered from it: timestamps, speaker label,
   text, and a plain line where reactions happened, for example
   `[01:12:40] reactions: fire x12, heart x9`. No JSON in this file.
3. **Find candidate moments from markers.** Markers closer than 20 seconds apart
   form one moment. A moment's weight is its number of reactions.
4. **Shape each moment into a clip.** A reaction comes after the thing it reacts to,
   so the clip is mostly before the marker. Start 45 seconds before the moment's
   first marker and end 10 seconds after its last, then move each end to the nearest
   sentence boundary in the transcript. Keep the result within 10 seconds to
   3 minutes. These numbers are starting values.
5. **Rank and name with a local language model.** The model reads each candidate's
   transcript and gives it a title, a one-line reason and a score. It may adjust the
   start and end within the transcript. It also reads the rest of the transcript in
   chunks and proposes moments the owner did not mark. Those are a second tier,
   labelled as unmarked.
6. **Cut.** Each suggestion is cut from the recording with stream copy, so there is
   no quality loss. A stream-copy cut can only start on a keyframe, and keyframes
   are every 2 seconds, so the cut starts at the keyframe at or before the chosen
   start. If the recording has two audio tracks, the clip keeps both.
7. **Caption.** Each clip gets a `.srt` caption file from the transcript, timed to
   the clip, and a second copy of the clip with those captions burned in.

**Output.** `D:\BBS-ScreenRecorder\Shorts\<recording stem>\`:

- `01_<title>.mp4` (clean), `01_<title>.srt`, and `01_<title>_captioned.mp4`, and
  so on, in ranked order.
- `suggestions.txt`: for each, the title, time range in the recording, tier, reason.
- `suggestions.json`: the same, machine-readable.

**Captions: three files per suggestion.** The owner said yes to captions burned in,
and also reframes to vertical in Premiere afterwards. Captions burned into a wide
clip are cut off or misplaced by a vertical crop. So each suggestion gets both, by
the owner's decision:

- The clean clip and its `.srt`, for reframing in Premiere, which can import and
  place the captions.
- A `_captioned.mp4` copy with the captions burned in, for reviewing a suggestion
  at a glance and for posting in the recorded shape.

Burning in means re-encoding, so only the captioned copy is re-encoded. It uses the
recording's own encoder at the Max quality setting. The clean clip stays a
stream copy. Caption style starts plain: white text with a dark outline, bottom
centre, sized to the clip's height. The owner adjusts it by eye.

### Local only, and why not Claude

The owner asked whether "my local claude can get ran" from another app "without
sharing data to the cloud". It cannot. Claude Code is a program on the owner's
machine, but the model runs on Anthropic's servers, and everything the model reads
is sent there. There is no offline Claude. Using it for clipping would send session
transcripts to a cloud model, which the owner ruled out.

So the language model is an open model that runs on this machine, through a local
runner (candidates: llama.cpp or Ollama). It sits behind one small interface in the
clipper (`rank(candidates, transcript) -> suggestions`), so the model can be swapped.

- The clipper makes no network calls. Model files are downloaded once, by the owner,
  as a setup step outside the clipper.
- Transcription and the language model both need the GPU's 8 GB. They run one after
  the other, each unloaded before the next loads.

**The known weak point.** A model that fits in 8 GB of video memory will judge "what
is a good moment" worse than a large cloud model, and cannot hold a 4-hour transcript
at once. That is why markers come first: the design still gives good suggestions if
the model only contributes titles and tidy boundaries.

### Alternatives rejected

| Alternative | Why not |
|---|---|
| Build clipping into the recorder process | Competes for the GPU with capture. Pacing comes first. |
| Send transcripts to a cloud model (including Claude) | Owner's rule: session transcripts cannot go to a cloud model. |
| Pure AI selection with no markers | Leans entirely on the weakest part, the local model. |
| Auto-crop clips to vertical | The owner wants verticals "manually reviewed and cropped" in Premiere. |
| An approval step before files are written | The owner wants suggestions dropped unattended. Review happens in Premiere. |
| Re-encode the clean clips for frame-exact starts | Costs quality. A start up to 2 seconds early is harmless in a suggestion. |
| Burned-in captions only, with no clean clip | A vertical crop in Premiere would cut the captions off. |
| Output a marker list for the multi-device edit instead of clips | The owner chose "just the app's recording". The session file still has the markers if this is wanted later. |

### Edge cases

- **No markers in the recording.** Only second-tier suggestions, labelled unmarked.
- **No audio in the recording.** No transcript. Clips are cut from markers alone
  with the fixed 45 and 10 second window, no captions, titles from the reaction mix.
- **Moments that overlap after shaping.** Merged if the result is 3 minutes or
  less. Otherwise the heavier one is kept and the other trimmed.
- **A marker in the first 45 seconds or last 10.** The clip is clamped to the
  recording.
- **A recording that was salvaged as MKV.** Works the same.
- **A recording with a region.** Clips have the region's shape.
- **Everyone talking at once in system audio.** No attempt to tell remote players
  apart. Labels are `me` and `others` only.
- **Very long recordings.** Processing time grows with length. Expected time for
  4 hours is unverified (section 10).

### Definition of done

**Test 9-A: markers reach the transcript.**

1. Record 5 minutes with audio, speaking throughout. Press the fire hotkey at about
   1:00 and the mark hotkey at about 3:00. Stop. Run the clipper.

Expected: the session file has both markers and the transcript segments. The
`.transcript.txt` has the speech with timestamps, a reactions line near 01:00 and a
mark line near 03:00, and no JSON.

**Test 9-B: suggestions from a real session.**

1. Record a session of at least 1 hour with audio, firing reactions at five moments.
2. Run the clipper and leave it.

Expected: a `Shorts` folder with at least five clips, one per marked moment, ranked.
Each is 10 seconds to 3 minutes, plays, has the recording's video quality (stream
copy, confirmed by ffprobe showing the same codec parameters), contains the moment
that was reacted to, and starts and ends at sentence boundaries to within the 2
second keyframe limit. Each `.srt` matches the speech when loaded with its clip.
Each `_captioned.mp4` shows the same captions in the picture, in time with the
speech, and the clean clip shows none. `suggestions.txt` gives a title and reason
for each.

**Test 9-C: local only.**

1. Disconnect the machine from all networks. Run the clipper on a recording.

Expected: it completes with the same kind of output.

**Test 9-D: stays out of the way.** While the clipper runs, Record is disabled.
While recording, "Find clips" is disabled and the command-line clipper exits with a
message.

---

## 10. Open questions

Each with what would settle it.

| # | Question | What settles it |
|---|---|---|
| 1 | Why does `ddagrab` drop frames on the Intel adapter, and what pipeline holds 60 fps on Displays 1 and 2? | Build step 0.5: the pacing tool run against the listed candidates. |
| 2 | Does the no-download NVENC path produce the same colours as the current pipeline? | Record a colour test pattern both ways, decode one frame from each, compare pixel values. |
| 3 | How does the app learn the exact clock time of ffmpeg's first video frame? | Build step 3.3: try ffmpeg's wall-clock timestamp options and progress output, and measure each against the flash-and-click test. |
| 4 | Does PyAudioWPatch expose WASAPI packet timestamps, or is a thin ctypes or other wrapper needed? | Read its API and try it in build step 3.1. |
| 5 | Which local language model, and which runner? | Build step 4.3: run two or three candidates that fit in 8 GB on one real session transcript, and have the owner judge the suggestions. |
| 6 | How long does the clipper take on a 4-hour session on this GPU? | Time it in build step 4.1. One published figure for a different GPU suggests around 20 minutes for transcription. |
| 7 | Is the burned-in caption style right (font, size, position)? | The owner watches one captioned clip from build step 4.2 and adjusts. |
| 8 | When the default output device changes mid-recording, should system audio follow it? | The owner's decision, after test 8-D shows what the silence behaviour feels like. |
| 9 | Should a crashed recording with separate audio files be joined automatically on next launch? | The owner's decision. Cheap to add once the join step exists. |
| 10 | Which sounds for the reactions, and under what licence? | Find or make six short sounds with a licence that allows bundling. Owner approves by ear. |
| 11 | Are the reaction motion values right (size, life, rise, lanes)? | The owner watches test 7-A and adjusts. |
| 12 | What language are sessions in? English is assumed for transcription. | Ask the owner. |
| 13 | Should the app bundle or pin one ffmpeg build instead of using PATH? | The owner's decision. The features here need a build with `ddagrab` region options. |
| 14 | Does `ddagrab` survive a display resolution change mid-recording? | Change resolution during a test recording and observe. |
| 15 | Is whole-number enlargement of small regions wanted as an export option? | The owner's decision after using native-pixel regions for a while. |

---

## 11. Build order

Each step is small, ends in something checkable, and leaves the app working. The
steps are grouped into seven sprints in `docs/SCHEDULE.md`. A build session takes
one sprint, builds its steps in order, runs each step's success check, and stops
for the owner's demo. The owner runs git.

Why this order:

- **Pacing first**, because it is the top constraint and the current app already
  misses it. The pacing tool then guards every later step.
- **Crop second**: cheap, self-contained, and useful at once for devlogs.
- **Hotkeys and markers before reactions**, because reactions need both, and
  because every session recorded from then on gathers markers for the clipper.
- **Audio after reactions**: it is the riskiest part and nothing before it depends
  on it.
- **Clipper last**: it needs audio and markers to exist.

### Phase 0: foundations and pacing

| Step | Build | Success |
|---|---|---|
| 0.1 | Test scaffolding: a `tests` folder, a test runner, one trivial passing test. Record the required ffmpeg capabilities in the README. | The test command runs and passes. |
| 0.2 | Pacing test tool (section 5.1), using the app's own command builder, with an animated test window. | Run on each display, it prints the figures, and on the current code it reports a fail on Display 1 at 60 fps. |
| 0.3 | Delivered fps measured after each recording, shown in the status line and written to a first version of the session file. | A recording's status line shows a figure that matches the pacing tool's for the same file. |
| 0.4 | No-download pipeline for displays on the encoder's adapter. Colour check (open question 2). | Display 5 records without fallback and passes the 60 fps thresholds. Colours match the current pipeline or the difference is reported to the owner. |
| 0.5 | Investigation on the Intel-driven displays. Candidates: `gfxcapture` with moving content, capture at the display's refresh rate with frame dropping to 60, QSV encode, a current ffmpeg build, display set to 60 or 120 Hz as a diagnostic. Then implement the winner. | Displays 1 and 2 pass the 60 fps thresholds, or the best achievable figures and their cause are written into this document for the owner to decide. |
| 0.6 | Status line names the capture method, and says when a fallback is in use. | Forcing a fallback shows it in the status line. |

### Phase 1: cropped recording

| Step | Build | Success |
|---|---|---|
| 1.1 | Coordinate module (section 5.6) with unit tests: ratio fitting, clamping to a display, even rounding, logical to physical conversion at 100%, 125% and 150%. | Unit tests pass. |
| 1.2 | `capture_command` accepts a region. No UI: the region comes from a development-only argument. | A recording with a 1280x720 region is exactly 1280x720 with the right content, on `ddagrab` and on `gdigrab`. |
| 1.3 | REGION row and the placement overlay. | Test 6-C passes. |
| 1.4 | Border during recording, excluded from capture. Region cleared after saving. | Test 6-A passes. |
| 1.5 | Settings panel with the gear icon and the border colour. Snapshot follows the region. | The colour changes the border. Test 6-D passes. |
| 1.6 | Scaled-display check. | Test 6-B passes. |

### Phase 2: hotkeys, markers, reactions

| Step | Build | Success |
|---|---|---|
| 2.1 | Global hotkey service (section 5.3). Start/stop and snapshot hotkeys, editable in settings, with conflict reporting. | Recording starts and stops by hotkey while another application has focus. A taken combination shows as failed in settings. |
| 2.2 | Session file markers and the mark hotkey. | Pressing mark during a recording adds a marker with a time correct to 0.1 s. |
| 2.3 | Reactions overlay window and one reaction (heart) by hotkey. | Tests 7-A and 7-D pass. |
| 2.4 | The other four emoji reactions and fireworks. Artwork and licence file added. | Test 7-B passes. |
| 2.5 | Macros and their editor in settings. Test buttons. | Test 7-C passes. |
| 2.6 | The owner tunes motion values (open question 11). | The owner says the motion is right. |

### Phase 3: audio

| Step | Build | Success |
|---|---|---|
| 3.1 | Standalone experiment, outside the app: capture system audio by WASAPI loopback to a file for 10 minutes with a timestamp log, with silence gaps filled. Settles open question 4. | The file's length matches the clock to within 40 ms, including a minute where nothing was playing. |
| 3.2 | The same for the microphone. | Same check. |
| 3.3 | Flash-and-click test mode and its measuring script. Experiment for the first video frame's clock time (open question 3). | The script prints a gap for a recording. A method for the first-frame time is chosen and written into this document. |
| 3.4 | Audio threads in the app, the start gate, and the join at stop with measured offsets. AUDIO toggle and settings. | Tests 8-A, 8-B, 8-E and 8-F pass. |
| 3.5 | Drift correction at the join. | Test 8-C passes. |
| 3.6 | Device loss handling. | Test 8-D passes. |
| 3.7 | Reaction sounds and their toggle (open question 10). | With system audio on, a reaction's sound is in the recording. With the toggle off, there is none. |

### Phase 4: clipper

| Step | Build | Success |
|---|---|---|
| 4.1 | `bbs_clipper`: local transcription into the session file, and the readable transcript with reaction lines. Time it (open question 6). | Test 9-A passes. |
| 4.2 | Candidates from markers, shaping by sentence boundaries, stream-copy cutting, `.srt` and a burned-in captioned copy per clip, the output folder. No language model yet: titles from the reaction mix. | On a real recording with markers, each marked moment yields a playable clean clip of valid length, a matching `.srt`, and a captioned copy whose captions are in time with the speech. |
| 4.3 | Local language model behind the interface: comparison of candidates (open question 5), then ranking, titles, reasons and second-tier suggestions. | Test 9-B passes and the owner has chosen the model. |
| 4.4 | "Find clips" in the recorder, the mutual lock with recording, the offline check. | Tests 9-C and 9-D pass. |

---

## 12. Facts and sources

### Measured on the owner's machine (2026-11-24 and 25)

- ffmpeg on PATH is the gyan.dev full build of 2025-09-25, with `ddagrab` options
  `video_size`, `offset_x`, `offset_y`, and with `gfxcapture` and `scale_d3d11`.
  Source: its own `-h filter=...` and `-filters` output.
- That build has no WASAPI device, and DirectShow lists microphones but no system
  output. Source: `-devices` and `-f dshow -list_devices`.
- The pacing figures in section 4.1.
- Adapter and display layout in section 3.
- A transparent, topmost, click-through Qt window is captured by `ddagrab`, with
  half-transparent pixels blended, and disappears from capture once
  `WDA_EXCLUDEFROMCAPTURE` is set on it. Source: a test window and pixel readback.
- `scale_d3d11` to NV12 after `ddagrab` failed on the Intel adapter with "Could not
  create the texture". Not tried on the NVIDIA adapter.
- `gfxcapture` on Display 1 delivered 30 fps on a mostly still screen. Not a fair
  test of it.

### From documentation

- `WDA_EXCLUDEFROMCAPTURE` shows the window only on a monitor and nowhere else,
  needs Windows 10 version 2004, applies only to the calling process's windows, and
  is not a security guarantee.
  [Microsoft: SetWindowDisplayAffinity](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity)
- `ddagrab` returns only D3D11 hardware frames, which NVENC can take directly; the
  ffmpeg wiki gives that as an example.
  [FFmpeg wiki: Capture/Desktop](https://trac.ffmpeg.org/wiki/Capture/Desktop?version=32),
  [ddagrab filter documentation](https://ayosec.github.io/ffmpeg-filters-docs/7.1/Sources/Video/ddagrab.html)
- ffmpeg has no WASAPI input; the request is open.
  [FFmpeg ticket 9408](https://trac.ffmpeg.org/ticket/9408)
- WASAPI loopback captures the mix being played by an output device.
  [Microsoft: Loopback Recording](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording?redirectedfrom=MSDN)
- `IAudioCaptureClient::GetBuffer` returns a performance-counter timestamp for the
  first frame of each packet, in 100-nanosecond units.
  [Microsoft: IAudioCaptureClient::GetBuffer](https://msdn.microsoft.com/en-us/library/dd370859)
- `RegisterHotKey` fails if the combination is already registered, reports presses
  through `WM_HOTKEY`, and has `MOD_NOREPEAT`.
  [Microsoft: RegisterHotKey](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-registerhotkey)
- Fluent Emoji is MIT licensed. Twemoji's graphics are CC BY 4.0. Source: the
  licence files in the `microsoft/fluentui-emoji` and `twitter/twemoji` repositories,
  read directly.
- Claude Code sends prompts and the content it reads over the network to the model.
  [Claude Code: data usage](https://code.claude.com/docs/en/data-usage)

### From secondary sources (treat as leads)

- A loopback stream delivers no data while nothing is playing; common fixes are to
  keep a silent stream playing or to fill with zeros.
  [GStreamer merge request 1588](https://gitlab.freedesktop.org/gstreamer/gst-plugins-bad/-/merge_requests/1588),
  [soundcard issue 166](https://github.com/bastibe/soundcard/issues/166)
- PyAudioWPatch offers WASAPI loopback devices from Python.
  [PyAudioWPatch on PyPI](https://pypi.org/project/PyAudioWPatch)
- faster-whisper large-v3 is reported to need roughly 2 to 4 GB of video memory and
  to run at about 12 times real time on an RTX 4070.
  [Local Whisper comparison](https://www.promptquorum.com/power-local-llm/local-whisper-stt-comparison)
- Clip-suggestion tools commonly hand a timestamped transcript to a language model
  and have a person review the result.
  [DEV Community: AI-powered clip selection](https://dev.to/ken_deng_ai/ai-powered-clip-selection-how-independent-video-editors-can-automate-highlight-reel-creation-5df5)

### Believed, not verified

- The frame drops on the Intel adapter are related to capturing a 144 Hz display at
  60 fps.
- After the current command fails on Display 5, the app falls back to `gdigrab`.
- A topmost overlay does not appear over an exclusive-fullscreen game.
- Qt 6 on Windows is per-monitor DPI aware by default, so the conversions in
  section 5.6 are sufficient.
- Premiere imports `.srt` caption files.
- A language model that fits in 8 GB is good enough for titles and boundaries.
- Stream-copy cutting at 2-second keyframes gives clip starts at most 2 seconds
  early.
