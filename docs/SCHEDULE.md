# BBS-ScreenRecorder: Sprint schedule

Written 2026-11-25. This groups the 25 build steps of `DESIGN.md` section 11 into
seven sprints. `DESIGN.md` stays the authority for what gets built. This file only
says in what chunks, and what the owner checks at the end of each chunk.

Step numbers (0.1, 1.3 and so on) and test names (6-A, 8-C and so on) refer to
`DESIGN.md`.

## How a sprint runs

1. A build session takes one sprint. It builds the steps in order and runs each
   step's own success check as it goes.
2. The sprint ends with the app working and a demo the owner runs by hand. The demo
   is the list under "You test" below.
3. The owner decides pass or fail. A sprint that fails its demo stays open: the
   next session fixes it before anything new starts.
4. On a pass the owner commits and tags (`sprint-1`, `sprint-2`, ...). Each tag is
   a known-good point to go back to. The owner runs git.
5. If what was built differs from `DESIGN.md`, the session updates `DESIGN.md` in
   the same sprint and says so in its report.

Sprints run in order. Each depends on the one before it.

## Overview

| Sprint | Name | Steps | What you see at the end | Size |
|---|---|---|---|---|
| 1 | Honest frame rate | 0.1 to 0.6 | The status line shows the real delivered fps and the capture method. Display 5 records at 60. | Large |
| 2 | Cropped recording | 1.1 to 1.6 | A REGION row, a box that follows the cursor, a coloured border, a settings panel. | Large |
| 3 | Hotkeys and reactions | 2.1 to 2.6 | Start and stop by hotkey. All six reactions and crowd macros on screen and in the file. | Large |
| 4 | Audio in the file | 3.1 to 3.4 | An AUDIO toggle. Recordings with separate system and microphone tracks, in sync over 10 minutes. | Large, riskiest |
| 5 | Audio that holds for a session | 3.5 to 3.7 | Sync still within 40 ms after 4 hours. Unplugging a device does not end the recording. Reaction sounds. | Medium |
| 6 | Clips without AI | 4.1, 4.2 | A transcript with reaction lines, and a Shorts folder of clips with captions, cut from your markers. | Medium |
| 7 | Local AI and Find clips | 4.3, 4.4 | Ranked, titled suggestions including unmarked moments, started from a button, working offline. | Medium |

Sizes are relative guesses, not measured. Sprint 1 and Sprint 4 each contain an
investigation whose length cannot be known in advance.

## Gate that every sprint must pass

A sprint is not done until all of these hold, whatever its demo shows.

**Quality**

- The unit tests pass.
- The pacing test passes the thresholds in `DESIGN.md` section 5.1 on every display
  that passed at the end of Sprint 1. This applies to every sprint that touches
  capture, the overlay or audio, which is Sprints 1 to 5.
- A recording made with every new option switched off is the same as before the
  sprint: same dimensions, same colour tags, pacing no worse.
- No recording, audio file or session file is ever deleted before its replacement
  has been verified to exist and play.
- The README is updated for anything the owner now does differently.

**Security**

- No network calls from the recorder or the clipper. Sprint 7 proves this for the
  clipper with the machine offline.
- Every child process is started with an argument list, never through a shell and
  never from a string built out of file names or settings.
- Any text that came from outside the code (clip titles from the language model,
  device names, text in a session file) is cleaned before it is used in a file
  name, a path or an ffmpeg filter argument.
- Session files and settings are read as plain JSON and `QSettings`. Nothing is
  loaded with `pickle` or `eval`.
- Each new dependency is named to the owner, with its licence and what it is for,
  before it is installed. Versions are pinned in `requirements.txt`.
- Hotkeys use `RegisterHotKey` only. No keyboard hook.
- Model files and the ffmpeg binary come from a source the owner chose. The session
  records where each came from and its checksum in the README.

---

## Sprint 1: Honest frame rate

**Goal.** The app delivers the frame rate it claims, and says so. Everything later
is measured against the tool built here.

**Builds.** Steps 0.1 to 0.6: test scaffolding, the pacing test tool with its
animated test window, delivered fps in the status line and in a first session
file, the no-download pipeline for the NVIDIA-driven display, the investigation on
the Intel-driven displays, and the capture method named in the status line.

**You see.**

- A pacing tool that prints frames, average fps, late frames and longest gap for
  each display.
- After every recording: `Saved BBS_....mp4 · 412 MB · 59.9 fps`, in orange with
  words when it misses.
- The capture method under the timer, and a plain statement when a fallback is used.
- A `.session.json` file beside each recording.

**You test.**

1. Run the pacing tool on each of the three displays at 60 fps for 60 seconds.
   Display 5 passes.
2. Record Display 5 for 30 seconds. The status line shows about 60 fps and the
   file plays with the same colours as an old recording.
3. Record Display 1 for 30 seconds. The fps in the status line matches what the
   pacing tool prints for that file.
4. Open the session file. It has the fps, capture method, encoder and display.

**Decision needed from you.** Whether to pin one ffmpeg build in `bin\` instead of
using whatever is on PATH (open question 13). Recommended: yes, pin the build that
is on PATH today, because every later sprint depends on its options.

**Risk and exit.** The cause of the dropped frames on Displays 1 and 2 is not
known. The investigation ends when every candidate in step 0.5 has been run
through the pacing tool. Then either Displays 1 and 2 pass, or the best figures
and their cause are written into `DESIGN.md` and you decide whether that is
acceptable. The sprint closes either way. It does not stay open waiting for a fix
that may not exist.

---

## Sprint 2: Cropped recording

**Goal.** Record one part of one display, at native pixels.

**Builds.** Steps 1.1 to 1.6: the coordinate module with unit tests, a region in
the capture command, the REGION row and placement overlay, the border, the
settings panel with border colour, snapshot of the region, and the scaled-display
check.

**You see.**

- A REGION row: `Full | 16:9 | 9:16 | 1:1 | 4:3`.
- A dimmed display with a box that follows the cursor, resized by the scroll
  wheel, with a pixel readout.
- A thin border in your colour for the whole recording, absent from the file.
- A gear icon that opens the settings panel.

**You test.**

1. Test 6-A: a 1280 x 720 region over a known window, 20 seconds at 60 fps. The
   file is exactly 1280x720 with only what was in the box.
2. Test 6-C: the box at every corner, largest and smallest size, then Esc.
3. Test 6-D: Snapshot with a region placed.
4. Change the border colour in settings and record again.
5. Test 6-B: set one display to 150% scaling in Windows and repeat test 6-A.

**Decision needed from you.** None before the sprint. After using it, whether the
ratio list is right.

**Risk.** Low. The scaling test is the one that can surprise, since all three
displays are at 100% today.

---

## Sprint 3: Hotkeys and reactions

**Goal.** Control the recorder without touching its window, and fire reactions
that are recorded.

**Builds.** Steps 2.1 to 2.6: the global hotkey service with start/stop and
snapshot, markers in the session file and the mark hotkey, the reactions overlay,
all five emoji reactions and fireworks with their artwork and licence file,
macros with their editor and Test buttons, and tuning of the motion with you.

**You see.**

- Recording starts and stops by hotkey while another application has focus.
- Six reactions rising from the bottom of the recorded area, on screen and in the
  file.
- A macro that floods the screen in your chosen mix.
- A hotkey list and a macro editor in settings, with a warning beside any
  combination another program already holds.

**You test.**

1. Start and stop a recording by hotkey from inside another application.
2. Test 7-A: one heart, and check its marker in the session file.
3. Test 7-B: all six reactions inside a 16:9 region. Nothing appears outside it.
4. Test 7-C: your example macro (Ctrl+I, 40/30/30, 10 per second) under the
   pacing test.
5. Test 7-D: pacing with the overlay present and nothing fired.
6. Watch the motion and say what to change (size, life, rise). The session adjusts
   and you watch again until it is right.

**Decision needed from you.** Default hotkeys for start/stop, snapshot, mark and
the six reactions. The session proposes a set and you change what you dislike.

**Risk.** The overlay must cost no frames. Tests 7-C and 7-D decide it. If the
macro fails pacing, the cap of 150 live reactions is lowered until it passes.

---

## Sprint 4: Audio in the file

**Goal.** Recordings with system audio and microphone on separate tracks, proved
in sync over 10 minutes.

**Builds.** Steps 3.1 to 3.4: the standalone system-audio and microphone capture
experiments, the flash-and-click test mode and its measuring script, then the
audio threads in the app, the start gate, the join at stop, the AUDIO toggle and
the audio settings.

**You see.**

- An AUDIO toggle on the main window and audio options in settings.
- An MP4 with one video track and two audio tracks.
- A script that prints the gap between a flash and a click in a recording.
- A plain message naming the device when audio cannot start.

**You test.**

1. Test 8-A: music playing and you speaking, 30 seconds. Open the file in
   Premiere and check the two tracks are separate.
2. Test 8-B: the flash-and-click test for 10 minutes. The gap is 40 ms or less at
   both ends.
3. Test 8-E: disable the microphone in Windows and press Record.
4. Test 8-F: audio off, 30 seconds. No audio track, pacing as before.

**Decision needed from you.** Approval of the audio capture library before it is
installed. The candidate is PyAudioWPatch. If it does not expose packet
timestamps, the alternative is a small wrapper written for this app, which adds
no dependency but more code.

**Risk and exit.** The riskiest sprint. Two unknowns: whether the library gives
the timestamps (open question 4), and how the app learns the clock time of the
first video frame (open question 3). The experiments in steps 3.1 to 3.3 come
first and are built outside the app, so if they fail the app is untouched. If no
method reaches 40 ms, the session reports the best figure and its cause, and you
decide before any audio code enters the app.

---

## Sprint 5: Audio that holds for a session

**Goal.** Audio that can be trusted for a real 4-hour session.

**Builds.** Steps 3.5 to 3.7: drift correction at the join, device loss handling,
reaction sounds and their toggle.

**You see.**

- A 4-hour recording whose sound is still in step with the picture at the end.
- A recording that carries on, with a note in the status line, when a device is
  unplugged.
- A sound per reaction, switchable in settings.

**You test.**

1. Test 8-C: the flash-and-click test for 4 hours. Leave it running. 40 ms or less
   at both ends.
2. Test 8-D: 2 minutes with silence for the first minute, microphone unplugged at
   90 seconds.
3. Fire each reaction with sound on and system audio on. The sounds are in the
   file. Turn sound off and repeat. They are not.

**Decisions needed from you.**

- The six sounds, by ear (open question 10). The session brings candidates with a
  licence that allows bundling.
- After test 8-D: whether system audio should follow a changed default device
  (open question 8), and whether a crashed recording should be joined
  automatically on next launch (open question 9).

**Risk.** Test 8-C takes 4 hours per attempt, so a failure costs a day. This
sprint is the right time to record a real session and keep it: Sprint 6 needs one.

---

## Sprint 6: Clips without AI

**Goal.** A recording with markers becomes a folder of clips, with no language
model involved yet. This proves the whole path from marker to file.

**Builds.** Steps 4.1 and 4.2: `bbs_clipper` with local transcription into the
session file, the readable transcript with reaction lines, candidate moments from
markers, shaping to sentence boundaries, stream-copy cutting, `.srt` files and
burned-in captioned copies, and the output folder. Titles come from the reaction
mix.

**You see.**

- `BBS_....transcript.txt`: your session as text, with lines such as
  `[01:12:40] reactions: fire x12, heart x9`.
- `D:\BBS-ScreenRecorder\Shorts\<recording>\` with, for each marked moment, a clean
  clip, its `.srt` and a captioned copy.
- How long the clipper took on your recording.

**You test.**

1. Test 9-A: a 5-minute recording with one reaction and one mark.
2. Run the clipper on the real session from Sprint 5. Each marked moment has a
   clip between 10 seconds and 3 minutes that plays and contains the moment.
3. Open one clean clip with its `.srt` in Premiere. The captions import and are in
   time.
4. Watch one captioned copy and say what to change about the caption style
   (open question 7).

**Decisions needed from you.**

- What language sessions are in (open question 12). English is assumed.
- Approval of faster-whisper and where its model file is downloaded from. You
  download the model once. The clipper never does.

**Risk.** Transcription time on a 4-hour session is unverified (open question 6).
If it is too slow, a smaller model is tried and the difference in accuracy shown
to you.

---

## Sprint 7: Local AI and Find clips

**Goal.** Suggestions that are ranked, titled and include moments you did not
mark, started from the recorder, with nothing leaving the machine.

**Builds.** Steps 4.3 and 4.4: the local language model behind the `rank`
interface, a comparison of two or three models on your real transcript, ranking,
titles, reasons and second-tier suggestions, the "Find clips" entry in the
recorder, the lock between recording and clipping, and the offline check.

**You see.**

- `suggestions.txt` with a title, a reason and a tier for every clip, in ranked
  order.
- Clips for moments you did not mark, labelled as unmarked.
- "Find clips" in the recorder, with progress in the status line.

**You test.**

1. Read the suggestions from two or three models on the same session and pick one
   (open question 5).
2. Test 9-B on a session of at least an hour with five marked moments.
3. Test 9-C: disconnect from all networks and run the clipper.
4. Test 9-D: Record is disabled while the clipper runs, and the clipper refuses to
   start during a recording.

**Decision needed from you.** Which model, and approval of the runner (llama.cpp
or Ollama) before it is installed. You download the model files.

**Risk.** A model that fits in 8 GB may judge moments poorly. If none is good
enough, the sprint still closes with the model used only for titles and tidy
boundaries, which is what the design planned for.

---

## What is finished after each sprint

A reason to stop early is fine. Each sprint leaves a complete tool.

| After sprint | The recorder can |
|---|---|
| 1 | Record any display at an honest frame rate and tell you what it delivered. |
| 2 | Record a part of a display. Enough for devlogs without sound. |
| 3 | Be driven by hotkeys, show reactions, and collect markers. |
| 4 | Record sound on two tracks. Enough for short recordings. |
| 5 | Record a full session with sound. |
| 6 | Turn your markers into clips with captions. |
| 7 | Suggest clips on its own, offline. |
