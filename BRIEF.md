# Kata desktop mate: build brief

Kata is a pixel-art fox that lives on the Windows desktop. This brief is the roadmap for building it in Claude Code, one milestone at a time. Python 3.14+, PySide6 (Qt 6 Widgets), Windows 10/11.

## What the finished app does

- Shows Kata in a transparent, frameless, always-on-top window with no taskbar button. Clicks on empty pixels go to whatever is underneath.
- Kata stands on the taskbar, wanders left and right, sits, and naps when left alone.
- Click Kata and it hops with hearts.
- Pick Kata up with the mouse and it dangles. Let go and it falls and lands.
- A tray icon gives a menu: pause, sit, sleep, size, start with Windows, quit. Settings are remembered.
- It ships as a Windows exe that runs without Python installed.

## Progress

- [x] M0 Run the starter
- [x] M1 Kata on the desktop
- [x] M2 Pick up, carry, drop
- [x] M3 Wander, sit, sleep
- [x] M4 React to a click
- [x] M5 Tray menu and settings
- [x] M6 Start with Windows
- [ ] M8 Package and polish

M7, Stand on windows, was moved to [After v1](#after-v1) on 2026-12-09. M8 keeps its number.

## How to run a session

1. Open this folder in Claude Code. It reads `CLAUDE.md` at the start of every session, so the project rules are already loaded.
2. For M0, paste:

   ```text
   Read BRIEF.md. We are on Milestone 0. Help me finish its checklist, then stop.
   ```

3. For every later milestone, type `/staged-plan the next unticked milestone in BRIEF.md`. It asks its questions, then saves a plan of one-commit steps in `docs/plans/`.
4. Say "next" to build one step. Claude Code can start the app and measure some of what is on screen with its run-kata skill, but it cannot see your desktop, so it asks you about the rest. Answer each check with pass or fail and what you saw.
5. When the last step is committed, it ticks the milestone above and proposes a pull request into `main`, showing you its title and description first.

If a session gets long, start a new one; the plan file carries the state.

## What already exists

See the "What's here" table in [README.md](README.md). Sprite facts (frame counts, fps, ground line, the `held` anchor, the walk's stride, the tray image's box) are in `src/kata/assets/kata.json`; the file layout and architecture rules are in `CLAUDE.md`.

## Milestones

Each section below is the input for that milestone's staged plan. When the milestone is done, its section shrinks to the goal and a link to the plan.

### M0 Run the starter

**Do**

- Create the virtual environment and install: see README.md.
- Run the preview, the tests and ruff.
- `git init`, first commit. Optionally create the GitHub repo and push.

**Done when**

- The preview shows all seven animations.
- 4 tests pass and ruff reports no problems.

### M1 Kata on the desktop

**Goal:** Kata stands on the taskbar, or on the screen's bottom edge when the taskbar auto-hides, in a window that doesn't look like a window.

Done. The plan, with its decisions, what was measured on the way and the watch-outs found: [docs/plans/2026-11-24-m1-window.md](docs/plans/2026-11-24-m1-window.md).

### M2 Pick up, carry, drop

**Goal:** drag Kata anywhere; on release it falls and lands.

Done. The plan, with its decisions, what was measured on the way and what was left open (two real screens, unchecked): [docs/plans/2026-11-24-m2-drag.md](docs/plans/2026-11-24-m2-drag.md).

### M3 Wander, sit, sleep

**Goal:** left alone, Kata behaves like a pet.

Done. The plan, with its decisions, what was measured on the way and what was left open (two real screens, unchecked): [docs/plans/2026-11-25-m3-wander.md](docs/plans/2026-11-25-m3-wander.md). The smoke test that standing on windows (After v1) would extend is the ten-minute one in `tests/test_window.py`, which drives the real `PetWindow`.

### M4 React to a click

**Goal:** click Kata, get a happy hop.

Done. The plan, with its decisions and what was measured on the way: [docs/plans/2026-11-26-m4-click.md](docs/plans/2026-11-26-m4-click.md). A click on a nap wakes Kata without a hop, and clicks during a hop are ignored.

### M5 Tray menu and settings

**Goal:** control Kata without a terminal, and keep choices between runs.

Done. The plan, with its decisions, what was measured on the way and what was left open (a second screen, unchecked): [docs/plans/2026-12-06-m5-tray.md](docs/plans/2026-12-06-m5-tray.md). The choices this brief left open:

- Pause wandering stops walks only: Kata still idles, sits, naps and hops. Sit and Sleep from the menu last until a click, and are not saved. Size, pause and always-on-top are saved in `%LOCALAPPDATA%\Kata\settings.json` on every change.
- One copy is kept by a named mutex, not a `QLockFile`, which a killed Kata leaves behind naming a process id that Windows may give to another Python.
- An uncaught error, in a timer or an event handler alike (PySide6 passes both to `sys.excepthook`), is appended to `crash.log` once, and then Kata quits with exit code 1, rather than repeating the error on every tick.
- Always on top is turned off and on through the window's `QWindow`: `QWidget.setWindowFlag` hides the window to change it, and Kata would blink.
- The tray image is one 24-pixel crop at 1:1, sized for 150% (see M8).

### M6 Start with Windows

**Goal:** an opt-in switch that brings Kata back after sign-in.

Done. The plan, with its decisions and what was measured on the way: [docs/plans/2026-12-08-m6-autostart.md](docs/plans/2026-12-08-m6-autostart.md). The choices this brief left open:

- The rules live in a no-Qt module, `kata.autostart`, tested against a dict standing in for the registry. `platform/windows.py` only reads, writes and deletes values (`UserRegistry`). The brief had `set_autostart` and `is_autostart_enabled` in `windows.py`.
- The item is ticked only when Windows will start this Kata: the Run value is exactly its command, and Task Manager's Startup apps hasn't disabled it. Task Manager keeps a mark of its own under `HKCU\...\Explorer\StartupApproved\Run`, also named `Kata`: `02…` enabled, `03…` disabled. Windows doesn't document it. Ticking the item in Kata deletes the mark, so the entry is enabled there again; Kata never writes one.
- From source the command is `"<venv>\Scripts\pythonw.exe" -m kata`, the path quoted. At sign-in Windows started it with no console window. Task Manager lists it as pythonw.exe with no publisher.
- The registry is the record: Start with Windows is not in `settings.json`, and the tick is read afresh each time the menu opens.

### M8 Package and polish

**Build**

- An app icon (`.ico`, several sizes) made from the sprite by a small script in `tools/`.
- A PyInstaller build with no console window that includes `kata/assets`. Start with a one-folder build. Take the exact flags from the current PyInstaller documentation, and confirm the `importlib.resources` loading in `sheet.py` and `sprites.py` works in the built exe.
- Autostart already stores the exe's path, quoted, when packaged (`kata.autostart.command`, since M6). Check it in the built exe.
- Crisp pixels at 125% and 150% display scaling: a pure, tested function chooses the scale so each sprite pixel covers a whole number of device pixels at the screen's `devicePixelRatio()`.
- The tray image too. Since M5 it is one 24x24 crop of the sheet at 1:1, sized for 150%, where the tray slot is 24 pixels. That it lands one sprite pixel per screen pixel there is inferred, not measured. At other scalings Windows resizes it. At 150% Qt asks the icon for 36 pixels, and given a larger image it picks that one and shrinks it smoothly (M5 plan, step 4).
- Hide Kata while a fullscreen app is in front. Slow the tick while asleep.
- A release workflow: a `v*` tag runs the checks, builds the PyInstaller exe on `windows-latest`, zips it and publishes it as a GitHub Release. CI also builds the package on every push without publishing it, so a broken build shows up before the tag does.
- A `CHANGELOG.md` in the Keep a Changelog format, with a "Known limitations" section (an unsigned exe, Windows only).
- README with a short GIF, then the `v1.0.0` tag.

**Check by hand**

- The exe runs on a Windows account or machine that has no Python.
- Start with Windows in the exe: ticked, the Run value names the exe, and Kata starts at the next sign-in. Look at the name and publisher Task Manager's Startup apps shows for it. From source it showed pythonw.exe with no publisher, although that file is signed and describes itself as "Python", so how Task Manager names an entry isn't known (M6 plan, step 3).
- Idle CPU stays under 1%.
- Windows SmartScreen may warn about an unsigned exe. That is expected.

## After v1

- A speech bubble, then reminders that use it: stretch, coffee, time to stop gaming.
- A study timer: Kata naps while you focus and wakes you when time is up.
- Come when called: Kata runs to the cursor on a hotkey.
- More art: new poses go in `tools/make_sprites.py`, new rows in the sheet.
- Stand on windows (was M7): other windows become platforms. Left out of v1 on 2026-12-09 because it isn't wanted for now. Its section below is kept as it was written for v1, to plan with `/staged-plan` if it comes back.

### Stand on windows (was M7)

**Goal:** other windows become platforms. This is the hard milestone; build it in the order below and keep each step working.

**Build**

1. `list_windows()` in `platform/windows.py` with `ctypes`: `EnumWindows`, keeping windows that are visible (`IsWindowVisible`), not minimised (`IsIconic`), not cloaked (`DwmGetWindowAttribute` with `DWMWA_CLOAKED`, 14), not tool windows, titled, and not Kata's own (`winId()`). Take each rectangle from `DwmGetWindowAttribute` with `DWMWA_EXTENDED_FRAME_BOUNDS` (9); `GetWindowRect` includes invisible resize borders.
2. Convert from Win32 physical pixels to Qt coordinates by dividing by the screen's `devicePixelRatio()`.
3. `platforms.py`: turn the window list (front to back) plus the screen floors into segments `(x0, x1, y)`. A window's top edge counts only where no window in front covers it. Add `support_under(feet, segments)` and `landing(prev_feet, next_feet, segments)`.
4. Poll the window list every 250 ms or so, not every frame.
5. `Body` lands on a segment only when moving down through it. If the segment under Kata moves, Kata rides it. If it disappears, or Kata walks past its end, the brain gets `released()` and Kata falls.
6. The brain's walking range becomes the current segment's ends.

**Check by hand**

- Drop Kata above a Notepad window: it lands on the title bar.
- Drag Notepad: Kata rides along. Minimise or close it: Kata falls to the taskbar.
- Kata walks to the end of the title bar and steps off.
- Maximised windows are ignored, since there is no room above them.

**Tests**

- Segment building with overlapping windows; landing; riding a moving segment; losing support.
- The M3 smoke test also runs with platforms built from a fake window list.
- Property test: for random sets of overlapping windows, no segment lies where a window in front of it covers it.

**Watch out**

- `EnumWindows` returns top-level windows front to back in practice; the segment logic relies on that order.
- Monitors with different scaling have different `devicePixelRatio()` values. Convert per screen.

## References

- Qt for Python: https://doc.qt.io/qtforpython-6/
- Claude Code setup: https://code.claude.com/docs/en/setup
- How Claude Code uses CLAUDE.md: https://code.claude.com/docs/en/memory
- Output styles, if you later want Claude Code to explain its choices as it builds: https://code.claude.com/docs/en/output-styles
