# Handoff

The running record between build sessions. `docs/SESSION_PROMPT.md` says how to use
it. Sessions edit this file. They never edit the session prompt.

## Current state

- **Current sprint:** 1, Honest frame rate (steps 0.1 to 0.6)
- **Status:** not started
- **Last updated:** 2026-11-26

Statuses used: `not started`, `in progress`, `built, waiting for the owner's demo`,
`closed`.

## Sprint log

| Sprint | Name | Status | Built on | Demo passed on | Tag |
|---|---|---|---|---|---|
| 1 | Honest frame rate | not started | | | |
| 2 | Cropped recording | not started | | | |
| 3 | Hotkeys and reactions | not started | | | |
| 4 | Audio in the file | not started | | | |
| 5 | Audio that holds for a session | not started | | | |
| 6 | Clips without AI | not started | | | |
| 7 | Local AI and Find clips | not started | | | |

## Current sprint: step progress

Filled in as the sprint is built. One row per step, updated after each step.

| Step | Status | Success check run | Result |
|---|---|---|---|
| 0.1 | not started | | |
| 0.2 | not started | | |
| 0.3 | not started | | |
| 0.4 | not started | | |
| 0.5 | not started | | |
| 0.6 | not started | | |

## Decisions the owner has made

Decisions made during build sessions. The design interview's decisions are already
in `DESIGN.md` and are not repeated here.

| Date | Decision | In the owner's words |
|---|---|---|
| | | |

## Decisions waiting for the owner

| Needed for | Question | Recommendation |
|---|---|---|
| Sprint 1 | Pin one ffmpeg build in `bin\` instead of using whatever is on PATH? (`DESIGN.md` open question 13) | Yes: pin the build that is on PATH today, because every later sprint depends on its options. |

## Dependencies approved

| Date | Name and version | Licence | Used for | Source |
|---|---|---|---|---|
| | | | | |

## Differences from the design

Places where what was built differs from `DESIGN.md`, with the date `DESIGN.md` was
updated to match.

| Date | Sprint | What differs and why |
|---|---|---|
| | | |

## Known problems and things carried over

Nothing yet. The defects in the app as first built are in `DESIGN.md` section 4.

## Believed but not verified

Nothing yet from build sessions. The design's own list is in `DESIGN.md` section 12.

## Notes for the next session

- No build work has been done. The code is the app as first built: four files in
  `bbs_recorder`, no tests.
- The repository is on GitHub at `NBacon659/bbs-screenrecorder`, branch `main`. The
  owner runs git.
- Sprint 1 needs the ffmpeg pinning decision above before step 0.1 records the
  required ffmpeg capabilities in the README.
