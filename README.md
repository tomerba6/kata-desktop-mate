# Kata desktop mate

[![CI](https://github.com/tomerba6/kata-desktop-mate/actions/workflows/ci.yml/badge.svg)](https://github.com/tomerba6/kata-desktop-mate/actions/workflows/ci.yml)

Kata is a pixel-art fox that will live on your Windows desktop: standing on the taskbar, wandering, sitting, napping and hopping when clicked.

Right now Kata lives along the bottom of your screen, in a window that doesn't look like one: no title bar, no border, no taskbar button, and see-through around the fox. Left alone, it walks left and right, turning at the screen's edges, sits, and naps with Zs after a quiet spell. Click it and it hops with hearts, then carries on with what it was doing; a click on a napping Kata wakes it. Pick it up with the left button and it dangles by the scruff; let go and it falls and lands, or flick it and it flies, without ever leaving the screen. You can catch it in mid-air.

Kata's head sits in the system tray. Click it there, or right-click Kata itself, for the menu: pause its wandering, tell it to sit or sleep until you click it, make it 2x, 3x or 4x, keep it on top of other windows or not, start it with Windows, and quit. Kata keeps the size, the pause and on-top in `%LOCALAPPDATA%\Kata\settings.json` for the next run. Only one Kata runs at a time, and if it ever crashes, it leaves the time and the error in `crash.log` beside the settings before it closes.

Start with Windows has Windows start Kata each time you sign in, with no console window. It is an entry in your Run key in the registry, the one Task Manager's Startup apps lists. Disable Kata there and the menu shows it unticked; tick it in the menu and it is enabled there again. Run from this folder, the entry points at this folder's `.venv`, so untick Start with Windows before you move or delete the folder. Task Manager lists it as pythonw.exe, with no publisher.

The rest gets built milestone by milestone in Claude Code. The roadmap is in [BRIEF.md](BRIEF.md).

![Kata's animations](docs/sprites-preview.png)

## Quick start (PowerShell)

```powershell
py --version                                   # needs Python 3.14 or newer
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m kata                   # Kata on the desktop; Quit is in its tray menu
.venv\Scripts\python -m kata.preview           # the sprite preview
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m mypy                   # types, strict
.venv\Scripts\python -m coverage run -m pytest # the tests again, measured
.venv\Scripts\python -m coverage report        # the 90% gate on the no-Qt modules
```

In the preview window, Left and Right switch animation, Space pauses and Esc quits.

CI runs ruff, mypy, the tests and the coverage gate on every push, on Python 3.14 and 3.15. The HTML coverage report and mutation testing (run by hand) are in the Commands list in [CLAUDE.md](CLAUDE.md).

Calling `.venv\Scripts\python` directly means you never have to activate the virtual environment, so PowerShell's script-execution policy can't get in the way.

## What's here

| Path | What it is |
| :-- | :-- |
| `BRIEF.md` | The roadmap: eight milestones to v1 (M0 to M8; M7 moved to after v1), each built from its own plan in `docs/plans/`, and ideas for after v1 |
| `CLAUDE.md` | Project rules Claude Code reads at the start of every session |
| `src/kata/assets/kata.png` | The sprite sheet: 7 animations, 48x48 frames |
| `src/kata/assets/kata.json` | Which row is which animation, frame counts, speeds, the walk's stride, and the box the tray image is cut from |
| `src/kata/app.py` | Starts Kata: one copy only, the crash log, the saved settings, the frames at the saved size, Kata standing on the floor, its window with a brain, the clock, the desktop and the log, Start with Windows for the way it runs, and the menu on the window and in the tray. `python -m kata` runs it |
| `src/kata/window.py` | Kata's window: frameless, see-through, on top unless told otherwise. Draws the current frame facing Kata's way, runs the tick (16 ms, about 60 Hz) that carries out what the brain decides, handles clicks, picking up, carrying and throwing, and carries out the menu's size, on-top and orders |
| `src/kata/menu.py` | The menu, on the tray icon and on a right-click on Kata: pause, sit, sleep, size, always on top, start with Windows, quit. Saves each change of setting at once; Start with Windows is kept in the registry, and read afresh each time the menu opens |
| `src/kata/brain.py` | Kata's brain: idle, walk, sit and sleep, how long each lasts and what comes next, the hop when clicked, held and fall from the window's events, and pause, sit and sleep from the menu. No Qt |
| `src/kata/settings.py` | The menu's choices kept between runs, as JSON: size, pause, on top. A missing or broken file gives the defaults. No Qt |
| `src/kata/crashlog.py` | Appends an uncaught error's time and traceback to `crash.log`. No Qt |
| `src/kata/autostart.py` | Start with Windows: the command Windows runs at sign-in (the venv's pythonw.exe from source, the exe when packaged), whether it will start this Kata, and turning it on and off, Task Manager's mark included. No Qt |
| `src/kata/platform/windows.py` | Windows calls: the named mutex that keeps Kata to one copy, and reading and writing the user's registry values. No Qt |
| `src/kata/body.py` | Kata's body: the feet point, walking, its speed in the air, gravity, landing, the screen edges. No Qt |
| `src/kata/drag.py` | One press of the mouse: a click or a drag, and how fast it was let go. No Qt |
| `src/kata/animator.py` | Which frame to show, from elapsed time; looping and one-shot animations. No Qt |
| `src/kata/geometry.py` | Where the window goes: the floor, the start spot, the window corner, the grip point and its mirror, the bounds, which screen Kata is on. No Qt |
| `src/kata/switches.py` | Developer switches such as `KATA_LOG`, and its log lines. No Qt |
| `src/kata/sheet.py` | Reads the JSON: frame size, ground line, animations, the tray image's box, and the walking speed from the stride. No Qt |
| `src/kata/sprites.py` | Cuts the sheet into frames, flips them for facing left, and cuts Kata's head for the tray |
| `src/kata/preview.py` | A plain window that plays each animation. `python -m kata.preview` runs it |
| `tests/test_animator.py`, `test_autostart.py`, `test_body.py`, `test_brain.py`, `test_crashlog.py`, `test_drag.py`, `test_geometry.py`, `test_platform_windows.py`, `test_settings.py`, `test_switches.py` | Tests for those ten modules; the animator, autostart, body, brain, geometry and settings ones include Hypothesis property tests, and the brain's include 180 seeded ten-minute runs. The registry tests write only in a scratch key of their own, never in the Run key |
| `tests/test_window.py` | Drives Kata's window headless, with a fake clock and made-up mouse events: carry, drop, throw, catch, a click and its hop, fast clicks, the screen edges, walking and turning, a new size, on-top, the menu's orders, and ten minutes of Kata's own behaviour, with clicks in the first two minutes |
| `tests/test_menu.py` | Drives the menu headless, with a fake Kata, a fake Start with Windows and the settings in a temporary folder: each item and its tick, saving, a save that fails, a registry that refuses, the log lines, and the tray icon |
| `tests/test_sheet.py` | Checks that the JSON is read correctly, the walking speed, and the tray image's box |
| `tests/test_sprites.py` | Checks that the JSON matches the PNG, that frames are cut, scaled and mirrored pixel for pixel, and that the tray image is Kata's head at 1:1 |
| `tests/test_make_sprites.py` | Checks that the committed sheet is what `make_sprites.py` draws |
| `tests/test_no_qt.py` | Checks that the no-Qt modules import no Qt, and that the coverage gate and the mutation run cover exactly them |
| `tests/test_inspect_kata.py` | Checks the pure helpers of `inspect_kata.py` |
| `tests/conftest.py` | Puts Qt on its offscreen platform, so no test opens a window; the shared QApplication; runs the tests marked `slow` last; Hypothesis profiles, including the repeatable `ci` one |
| `tools/make_sprites.py` | Draws the sprite sheet from code |
| `tools/inspect_kata.py` | Measures Kata on the real desktop: window styles, focus, click-through, paws on the floor, CPU use. Read-only |
| `.claude/skills/run-kata/SKILL.md` | Tells Claude Code when and how to use `inspect_kata.py` |
| `docs/sprites-preview.png` | Enlarged contact sheet of every frame |
| `docs/plans/` | One plan per milestone, with its steps, decisions and session log |
| `.github/workflows/ci.yml` | CI: lint, types, tests and the coverage gate on every push |
| `cosmic-ray.toml` | Mutation testing settings, for runs by hand |

## Changing the art

The fox is drawn by `tools/make_sprites.py`: a hand-drawn head stamp plus simple shapes for body, legs and tail, moved a pixel or two per frame. Edit the head, the palette or a pose, then run:

```powershell
.venv\Scripts\python tools\make_sprites.py
```

It rewrites `kata.png`, `kata.json` and the preview image.
