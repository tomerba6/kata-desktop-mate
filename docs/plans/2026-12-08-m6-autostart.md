# M6: Start with Windows

**Status:** done · **Branch:** `m6-autostart` off `main` at `46b0630` · **Started:** 2026-12-08

> **Closed 2026-12-09.** All four steps shipped, plus a separate docs commit before step 1 (the
> run-kata calibration note). The changes from the plan are under Deviations: the registry code
> is one small class, `UserRegistry`, not three functions, and step 2 added a test to
> `tests/test_autostart.py`.
>
> **Measured at the close:**
> - 412 tests pass under both Hypothesis profiles. The eleven no-Qt modules are at 100% of lines
>   and branches under the coverage gate. ruff, its format check and mypy (strict) are clean.
> - The mutation run in step 2 killed 1477 of 1663 mutants. The 186 left are explained in the
>   Session log, under step 2; the one that pointed at a real gap (`==` as `is` in `enabled()`)
>   is now killed. No no-Qt module changed after it, so it wasn't repeated.
> - Your hand checks in step 3: A to F all pass. At sign-in, Explorer started the stored command
>   14 s after it started, as `pythonw.exe` with no console window; run-kata found the styles as
>   before and `floor` gap 0.
> - Seen on the way: Task Manager lists the entry as pythonw.exe with no publisher, and keeps a
>   mark of its own (`02…` enabled, `03…` disabled), which ticking in Kata removes.
> - Not checked: the packaged exe (M8, which now checks Start with Windows in it), and a second
>   screen.
> - CI on `m6-autostart` runs when the branch is pushed.

## Context

BRIEF.md's M6 is an opt-in switch that brings Kata back after sign-in. The menu's "Start with
Windows" item, which has been greyed out since M5, becomes a tick. Ticking it stores a command
under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `Kata`, and Windows runs that
command at each sign-in, with no console window. Unticking it removes the command.

What shapes the plan, observed on this machine (read-only):

- **`-m kata` works from any folder.** Kata is installed in the venv in editable mode
  (`.venv\Lib\site-packages\__editable__.kata_desktop_mate-0.1.0.pth`). Windows starts Run
  commands in a folder of its own choosing, so this matters. The venv has both `python.exe` and
  `pythonw.exe`, plus `kata.exe`, pip's launcher for pyproject's `gui-scripts`.
- **You disable startup apps in Task Manager, and Windows keeps their Run values when you do.**
  `HKCU\...\Explorer\StartupApproved\Run` holds a mark for each entry. Discord, Steam, Docker
  Desktop and six others are marked `03…` (disabled), and their Run values are still there.
  OneDrive, Teams and four others are marked `02…` (enabled). Every mark is `REG_BINARY` except
  `GalaxyClient`'s, which is an empty `REG_SZ`. Microsoft doesn't document this format.
- **Task Manager will likely list Kata as "Python".** The venv's `pythonw.exe` describes itself as
  "Python", published by the Python Software Foundation. `kata.exe` has no version info at all.
  What Task Manager really shows is checked in step 3.
- **No test starts `kata.app`.** Wiring the app touches no test that could reach the real
  registry.
- **Baseline:** 380 tests pass at `46b0630`.

Not in scope: the packaged exe (M8). Its command is built and tested here, but it is first run in
M8.

## Decisions

From the interview (2026-12-08):

1. **Branch:** `m6-autostart` off `main` at `46b0630`. It is merged through a pull request with a
   merge commit.
2. **The tick follows Task Manager too.** The item is ticked only when Kata will really start. If
   Kata is disabled in Task Manager's Startup apps, the item shows unticked. Ticking it in Kata
   removes Task Manager's "disabled" mark, so Task Manager shows Enabled again.
3. **The sign-in check:** first I run the stored command the way Windows would, and measure the
   result. Then, while step 3 waits uncommitted, you sign out and in once. Signing out closes this
   terminal. When you're back, run `claude --continue` in the repo and tell me what you saw. I
   then check the running Kata: its process, and when it started.

Defaults chosen without asking (approved with the plan):

- **Where the code goes.** A new no-Qt module, `src/kata/autostart.py`, holds the rules: the two
  key paths, the value name, building the command, what counts as on, and turning it on and off.
  It reaches the registry through a small interface (a Protocol), so its tests use a fake backed
  by a dict. `src/kata/platform/windows.py` gets three small functions on `HKEY_CURRENT_USER`:
  read a value, write a string, delete a value. BRIEF had `set_autostart`/`is_autostart_enabled`
  in `windows.py`. This split keeps the rules testable on any machine and inside the mutation
  run, and keeps `windows.py` to "small functions" as CLAUDE.md asks. BRIEF is corrected at the
  close.
- **The command.** From source, the `pythonw.exe` beside `sys.executable`, quoted, then
  ` -m kata`. That is the brief's choice; `kata.exe` is not used. When packaged
  (`getattr(sys, "frozen", False)`), `sys.executable` quoted, with nothing after it. The path is
  always quoted, so a folder with spaces works. If Kata is already running under `pythonw.exe`,
  the command comes out the same.
- **What "on" means.** The Run value is exactly this Kata's command, and Task Manager's mark, if
  there is one, isn't "disabled". Disabled means a `REG_BINARY` whose first byte is 3. Anything
  else counts as enabled, `GalaxyClient`'s empty `REG_SZ` included. Another command under the
  name `Kata` (an old folder, another copy) shows unticked, and ticking replaces it. A tick that
  said on would otherwise hide a command that no longer starts anything.
- **Turning on** writes the Run value as `REG_SZ` and deletes the mark. **Turning off** deletes
  both. Kata never writes a mark; it only removes one, so it never relies on the mark's format
  beyond reading the first byte.
- **Not in `settings.json`.** The registry is the record, as M5 decided. The tick is read from it
  when the menu is built, each time the menu opens, and after each pick. That way a change made in
  Task Manager shows up.
- **Failures.** A write that raises `OSError` logs `autostart-not-set error=<Class>`. A read that
  raises logs `autostart-not-read error=<Class>` and shows the item unticked. Either way Kata
  carries on, as with `settings-not-saved`.
- **New KATA_LOG lines.** `menu item=autostart checked=…` for each pick, and `autostart on=…` once
  at start, after the `settings` line.
- **Tests never touch the real keys.** The tests for `windows.py` work in a scratch key,
  `HKCU\Software\KataTests\<uuid>`, which each test deletes afterwards. A test that dies midway
  leaves only that harmless key, never a command that Windows would run at sign-in. The tests for
  `autostart.py` use the dict.
- **Mutation:** one run after step 2, over the eleven no-Qt modules. Every survivor is killed or
  explained in the Session log. It is repeated at the close only if step 3 or 4 changes a no-Qt
  module. Kata isn't started while it runs.
- **Hand checks** come as a timed script of lettered parts. Each part starts with an action I can
  match against the log or the registry, and is answered only after you've seen the result.

## Approach

Each step is one commit that leaves the project building with its tests passing. Commands run from
the repo root in PowerShell. Every step also runs pytest under both Hypothesis profiles, the
coverage gate, mypy, ruff and the format check. *Verify (me)* lists what comes on top of that.

### 1. The start-with-Windows switch, without Qt

The rules for the command, and for on and off, tested against a fake registry. Files:
`src/kata/autostart.py` (new), `tests/test_autostart.py` (new), `pyproject.toml`,
`cosmic-ray.toml`, CLAUDE.md (Layout: `autostart.py`, no Qt).

- [x] Write the failing tests:
      - the command from source, for `C:\Kata\.venv\Scripts\python.exe`, is
        `"C:\Kata\.venv\Scripts\pythonw.exe" -m kata`; from `pythonw.exe` it is the same; packaged,
        for `C:\Program Files\Kata\Kata.exe`, it is that path quoted, alone;
      - property, on Windows only (skipped elsewhere): for any folder name with spaces, non-ASCII
        letters and the other characters Windows allows, `CommandLineToArgvW` splits the command
        back into the exact path, then `-m`, `kata` (or the exe path alone);
      - with the dict registry: off when nothing is there; after turning on, the Run value is the
        command and there is no mark; after turning off, neither is there; turning off with
        nothing there raises nothing;
      - another command under `Kata` counts as off, and turning on replaces it;
      - a mark of `03…` counts as off, and turning on removes it; `02…`, an empty `REG_SZ` and an
        empty `REG_BINARY` count as on;
      - the key paths and the value name are the documented ones, written out in the test;
      - an `OSError` from the registry passes through, for the menu to handle;
      - property: from any starting state (any Run value or none, any mark of any type or none),
        after turning on or off, it reads back as what was asked, and no other value in the fake
        changes.
- [x] Run them and see them fail for the right reason (no `kata.autostart`); implement. Add the
      module to the coverage `include` and to `module-path`, and mark it in CLAUDE.md's Layout.

**Verify (me):** the checks above, `tests/test_no_qt.py` included
**Verify (you):** nothing beyond the tests
**Commit:** `feat: the start-with-Windows switch, without Qt`

### 2. The user's registry, in `platform/windows.py`

The real registry behind that interface. Files: `src/kata/platform/windows.py`,
`tests/test_platform_windows.py`.

- [x] Observe first, in a scratchpad script that writes only to a scratch key: what `winreg` gives
      back for a `REG_SZ`, a `REG_BINARY` and an empty `REG_SZ`, and what it raises for a missing
      value, a missing key, and a delete of either. Read the real `StartupApproved\Run` key too,
      read-only. Note the results in the Session log.
- [x] Write the failing tests, each in its own scratch key, deleted afterwards:
      - a written string reads back as the same text, stored as `REG_SZ` (checked with the test's
        own `winreg` call);
      - writing creates a missing key, and writing again overwrites;
      - a `REG_BINARY` the test writes reads back as those bytes;
      - a missing value and a missing key both read as None;
      - delete removes the value; deleting a missing value or key raises nothing;
      - the off-Windows import test also finds no registry functions.
- [x] Run them and see them fail for the right reason; implement. Update the module's docstring.
- [x] The mutation run over the eleven no-Qt modules, with every survivor killed or explained in
      the Session log.

**Verify (me):** the checks above; `reg query` on the real Run key shows no `Kata` value and
nothing new, and `HKCU\Software\KataTests` is gone after the suite
**Verify (you):** nothing beyond the tests
**Commit:** `feat: read and write the user's registry values`

### 3. Start with Windows in the menu, and Kata at sign-in

The user-facing step. Files: `src/kata/menu.py`, `src/kata/app.py`, `tests/test_menu.py`.

- [x] Write the failing tests, with a fake switch:
      - the item is enabled, ticked as the switch says when the menu is built;
      - on each opening, the tick follows a change made outside the menu (Task Manager);
      - ticking it turns the switch on, logging `menu item=autostart checked=True`; unticking
        turns it off; `settings.json` is not touched;
      - a turn that raises `OSError` logs `autostart-not-set error=PermissionError`, and the tick
        shows what the switch then says;
      - a read that raises logs `autostart-not-read`, and shows the item unticked;
      - the items-in-order test: Start with Windows is enabled.
- [x] Run them and see them fail for the right reason; implement. In `app.py`, build the switch
      with the real registry and the command for `sys.executable` and `frozen`, log
      `autostart on=…`, and hand it to the menu. Update both modules' docstrings.

**Verify (me):**
- A run-kata launch: focus kept, styles and rect as before, `floor` gap 0, `autostart on=False`.
- During your checks: after each pick or Task Manager change, `reg query` on the Run value and on
  the mark.
- The stored command, run the way Windows would: a scratchpad script hands the exact registry
  string to `CreateProcess` from a folder outside the repo. Then a run-kata report: focus kept,
  styles as before, `floor` gap 0. The process is `pythonw.exe`, and no new console window
  appears (console and Windows Terminal windows counted before and after).
- M5 step 5's crash probe again, but run by `pythonw.exe`, which has no stdout or stderr: one
  `crash.log` entry in Qt's test folder, and exit code 1.
- After you sign in again: the running Kata's interpreter is `pythonw.exe`, started after your
  sign-in, and run-kata reports focus kept and `floor` gap 0.

**Verify (you):** a timed script, sent when the step is built, in this order:
- **A.** Open Kata's menu: Start with Windows is enabled and unticked. Tick it.
- **B.** In Task Manager's Startup apps: is Kata listed, under what name and publisher, and is it
  Enabled? Disable it there, then open Kata's menu: the item is unticked.
- **C.** Tick it in Kata's menu, then reopen Task Manager: Kata shows Enabled.
- **D.** Untick it: reopened, Task Manager no longer lists Kata.
- **E.** Tick it again, Quit Kata, sign out and in: Kata appears on its own, with no console
  window, and its menu shows the item ticked. Then `claude --continue`.
- **F.** M5's items still work: a size change and Pause wandering.

**Commit:** `feat: Start with Windows in the menu`

### 4. Docs and memory sync, and close M6

- [x] Update the README, docs and CLAUDE.md wherever this milestone changed what they say, and
      re-measure every number they quote:
      - README: the menu paragraph, the "What's here" table (`autostart.py` and its tests), and a
        note that from source the stored command points into this folder's `.venv`, so untick it
        before moving or deleting the folder;
      - run-kata's SKILL.md: the new log lines, and a gotcha: with Start with Windows on, a Kata
        may already be running after sign-in, and `--launch` then gets `already-running`;
      - CLAUDE.md: the Layout (`autostart.py`, and `platform/windows.py` without "later
        autostart").
- [x] The mutation run again, only if a no-Qt module changed after step 2. (None did.)
- [x] Tick M6 in BRIEF.md and cut its section to the goal, a link to this plan, and the choices
      the brief left open (the Task Manager mark, where the rules live).
- [x] Update the memory files, if this milestone taught something worth keeping.

**Verify (me):** each changed claim checked against the code or a command
**Verify (you):** read the diff
**Commit:** `docs: M6 docs sync`

Then, as CLAUDE.md says: ask before pushing the branch, wait for CI to pass, and show you the pull
request's title and description before opening it.

## Files

- **To change:**
  - `src/kata/autostart.py` (new, no Qt): the key paths, the value name, `command`, the registry
    Protocol, and the switch (on, turn on, turn off);
  - `src/kata/platform/windows.py`: read, write and delete a value under `HKEY_CURRENT_USER`;
  - `src/kata/menu.py`: Start with Windows enabled, its tick, its pick, its two failure lines;
  - `src/kata/app.py`: the switch built and handed to the menu, and the `autostart` line;
  - tests: `test_autostart.py` (new), `test_platform_windows.py`, `test_menu.py`;
  - `pyproject.toml`, `cosmic-ray.toml`, CLAUDE.md, README.md, BRIEF.md,
    `.claude/skills/run-kata/SKILL.md`.
- **To reuse:**
  - the `sys.platform` guard, `# pragma: no branch`, and the off-Windows import test in
    `src/kata/platform/windows.py` and `tests/test_platform_windows.py`;
  - `KataMenu.tick_item`, `follow_pet` (re-read on `aboutToShow`) and the `keep` failure pattern
    in `src/kata/menu.py`; the `Rig` and `shown` in `tests/test_menu.py`;
  - `printing_log` / `silent_log` in `src/kata/app.py`;
  - `tools/inspect_kata.py`: `--launch`, the report and `--kill`; M5 step 5's crash probe, as
    described in its Session log.

## Verification

Once step 4 is in:

- **Tests and gates:** every test passes under both Hypothesis profiles. The eleven no-Qt modules
  stay at 100% of lines and branches under the coverage gate. mypy, ruff and the format check
  are clean, and CI is green on 3.14 and 3.15.
- **Mutation:** the milestone's run has every survivor killed or explained.
- **The registry:** ticking the item writes `Kata` to the Run key (`reg query
  HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Kata`), unticking removes it, and a
  Task Manager disable shows as unticked.
- **Sign-in:** Kata comes back on its own, under `pythonw.exe`, with no console window.

## How to work this plan

- **Resume:** be on the branch above, read this whole file, and take the first step not `[x]`.
  `git log --oneline` on this file shows one commit per finished step; check the ticks against it.
- **One step per request.** For "do 3 and 4", commit each once its checks pass unless it needs
  the user's eyes or ears; the last one waits.
- **Mark the step *(in progress)*** before starting. Wrong branch, or changes that belong to no
  step: stop and ask.
- **Tests first** for logic: see the new test fail for the right reason, then implement.
- **Stop uncommitted:** run *Verify (me)*, mark it *(built, awaiting your ok)*, add a Session log
  line naming any choice this plan didn't settle, and report: what changed, the check and its
  result, what the user should check, what you decided on your own, and "ok to commit it, or tell
  me what to change".
- **The user's ok commits it** ("ok", "approved", or moving on): tick `[x]` with the date, stage
  the step's files and this file by path, and use the step's *Commit* line. Never push.
- **Feedback** on a waiting step: change it, check again, keep it waiting.
- **Plan wrong?** Do the right thing and note it under Deviations; ask first if it changes a
  decision or the scope.
- **Last step committed:** set **Status:** to `done` and add a closing note under the title.

## Progress

- [x] **Plan approved** (2026-12-08)
- [x] **1. The start-with-Windows switch, without Qt** (2026-12-09)
- [x] **2. The user's registry, in `platform/windows.py`** (2026-12-09)
- [x] **3. Start with Windows in the menu, and Kata at sign-in** (2026-12-09)
- [x] **4. Docs and memory sync, and close M6** (2026-12-09)

### Deviations

- **2:** The plan said `windows.py` gets three small functions. They are the three methods of
  one small class, `UserRegistry`, so it fits `kata.autostart`'s `Registry` as it is, and step 3
  hands `UserRegistry()` to the switch. `windows.py` imports `Value` from `kata.autostart` for
  `read`'s return type.
- **2:** `tests/test_autostart.py` changed too, though the step's file list didn't name it: one
  test, for a survivor of the mutation run. Added with the user's ok (Session log, step 2).

### Session log

- **2026-12-08:** Plan approved. Baseline: 380 tests passing under both Hypothesis profiles,
  HEAD `46b0630`.
- **2026-12-09:** Before step 1, a separate commit (`50ea014`), asked for by the user after a
  prompt audit: run-kata's SKILL.md now says M1's calibration covered the lines the report had
  then, since the `cpu` line came later.
- **2026-12-09, step 1:** Choices the plan left open:
  - The names: `command(executable, frozen)`, and `Autostart(registry, command)` with
    `enabled()` and `turn(on)`. `Registry` is a Protocol of `read`, `write` and `delete`, each
    taking the key path and the value name. `Value` is what winreg gives back for a value:
    `str | bytes | int | list[str]`. `DISABLED = 3` is the first byte of a disabling mark.
  - `command` takes a `PureWindowsPath`, so the tests work it out the same way off Windows,
    where a `Path` would take the backslashes for part of a file name.
  - `turn(True)` writes the Run value first and then deletes the mark, so a refused write
    changes nothing. `turn(False)` deletes the Run value, then the mark. `enabled()` reads the
    mark only when the Run value is this Kata's.
  - Only `bytes` starting with 3 disable. A string mark, even `"\x03"`, or a number counts as
    enabled; the tests cover both, and GalaxyClient's empty string.
  - That 2 means enabled and 3 disabled is read from the marks on this machine, not seen in
    Task Manager yet; step 3's check B shows it.
  - Test helpers: `FakeRegistry` (a dict) and `RefusingRegistry` (raises `PermissionError`).
    `DISABLED_MARK` is made up in the shape seen (a 3, then 8 bytes of time), not copied from
    this machine's registry. The property test also puts values named `Kata` under a third key,
    to show that only the two places change.

  Observed:
  - **Tests first:** collection failed on the missing `kata.autostart`. Against a stub with the
    right names (an empty command, never on, turning that does nothing), 17 of the 20 tests
    failed. The 3 that passed hold either way: the key names, "off when nothing is there", and
    "turning off with nothing there raises nothing".
  - **`tests/test_no_qt.py`** failed for the coverage gate, the mutation run and CLAUDE.md's
    Layout, naming `kata.autostart` each time, until it was in all three.
  - **Speed:** the slowest new test took 0.11 s, so none is marked `slow`.

  Results: 400 tests pass under both profiles. All eleven no-Qt modules are at 100% of lines and
  branches, and mypy, ruff and the format check are clean.
- **2026-12-09, step 2:** Observed first, with a scratchpad probe that wrote only under
  `HKCU\Software\KataTests\probe-<uuid>` and removed it:
  - **What winreg gives back:** a string value is a `str` (an empty one is `""`), a binary value
    is `bytes`, a DWORD is an `int`. An empty binary value comes back as `None`, like a missing
    one; `kata.autostart` counts both as no mark, so either way it means enabled.
  - **What it raises:** a missing value, a missing key, and deleting either all raise
    `FileNotFoundError` (WinError 2). Writing again overwrites. `CreateKeyEx` makes a key two
    levels down at once. `DeleteKey` on a key that still has a subkey raises `PermissionError`
    (WinError 5), so the tests' clean-up deletes from the bottom up.
  - **The real marks**, read only: 6 binary values starting with 02, 9 starting with 03, all 12
    bytes long, and one empty string.

  Choices the plan left open:
  - `UserRegistry` (see Deviations): `read` returns winreg's value, or None on
    `FileNotFoundError`; `write` uses `CreateKeyEx` with `KEY_SET_VALUE` and stores `REG_SZ`;
    `delete` opens with `KEY_SET_VALUE` and swallows only `FileNotFoundError`. Any other refusal
    raises.
  - The tests set up and check values with winreg directly (`put`, `stored`, `gone`), not through
    the module, and `user()` is typed as `kata.autostart.Registry`, so mypy checks the fit. Each
    test's key is `Software\KataTests\<uuid>`, made only by the test, and the fixture deletes it,
    and `KataTests` when empty.
  - A snapshot of the real Run and StartupApproved keys was taken before the step, to compare
    with after.

  Observed:
  - **Tests first:** the 7 registry tests failed on the missing `UserRegistry`; the off-Windows
    test passed, since off Windows the class doesn't exist either way. Against a stub (reads
    None, writes and deletes nothing), 4 failed at first. The delete test passed by reading back
    through the stub, so it now checks with its own winreg call, and 5 failed. The 2 that pass
    against the stub hold either way: a missing value reads None, and deleting a missing one
    raises nothing.
  - **mypy:** the test helper that stores a value needed `str | bytes`, not `object`: typeshed
    matches `SetValueEx` by the registry type.
  - **The real keys:** after the suite, and again after the mutation run, the Run and
    StartupApproved keys matched the snapshot exactly, there was no `Kata` value, and no
    `KataTests` key was left.
  - **Mutation run**, over the eleven no-Qt modules: 1477 of 1663 killed in 4464 s, none timed
    out or incompetent, and `git status` showed every module back as before. The 186 left:
    - **As at the close of M5 (117):** module for module, the same (`brain` 61, `crashlog` 22,
      `platform/windows` 17, `body` 11, `settings` 4, `drag` 1, `geometry` 1).
    - **Type hints (66 new):** the `|` in `type Value = str | bytes | int | list[str]`, in
      `Registry.read`'s and `_disables`'s `Value | None` (55, in `autostart.py`), and in
      `UserRegistry.read`'s return type (11), swapped for each other operator. Python never
      evaluates them: hints aren't evaluated under `from __future__ import annotations`, and a
      `type` alias only when something asks for its value. mypy strict rejects each kind
      (`valid-type`, checked on mutated copies of both files), and CI runs mypy.
    - **`SetValueEx`'s reserved argument, 0 as 1 or -1 (2 new):** Python documents it as ignored,
      and under both mutants the write tests still found the text, stored as `REG_SZ`.
    - **`enabled()`'s `==` as `is` (1 new), now killed:** the dict registry handed back the very
      string written, so `is` held in the tests. The real winreg makes a new string on each read,
      so with it Kata would never show as started. With the user's ok,
      `test_a_command_read_back_as_a_new_string_still_counts_as_on` was added to
      `tests/test_autostart.py`. It failed against the mutant put in by hand, alone of the 21,
      and passed once `==` was back; `git diff` showed `autostart.py` as committed.

  Results: 408 tests pass under both profiles. All eleven no-Qt modules are at 100% of lines and
  branches, and mypy, ruff and the format check are clean.
- **2026-12-09, step 3 (before the hand checks):** Choices the plan left open:
  - `menu.py` has a second Protocol, `Switch` (`enabled()`, `turn(on)`), which
    `kata.autostart.Autostart` fits. `KataMenu` takes it as `autostart=`.
  - The tick is read through `started()`, which logs `autostart-not-read` and gives False when
    the read raises, at build, on every `aboutToShow`, and after each pick. A failing registry
    logs once per opening.
  - `app.py` builds `Autostart(UserRegistry(), command(PureWindowsPath(sys.executable), frozen))`,
    with `frozen = getattr(sys, "frozen", False)`, and logs `autostart on=` from the menu's
    first tick, so the registry is read once at start.
  - The hand checks run F before E, so the sign-out, which ends this session, comes last, in a
    round of its own.

  Observed:
  - **Tests first:** every menu test failed on the missing `autostart` argument. Against a stub
    that took it and did nothing, the 7 new or changed tests failed and M5's 10 others passed.
  - **The stored command, started the way Windows would:** a scratchpad probe handed the line to
    `CreateProcess` from `C:\Windows\System32`. A first try passed it as a PowerShell argument,
    and PowerShell 5.1 dropped its quotes (both processes' command lines showed the path
    unquoted), so that run doesn't count. Read from a file, the exact line,
    `"C:\Users\tomer\PycharmProjects\kata-desktop-mate\.venv\Scripts\pythonw.exe" -m kata`,
    reached both processes: the venv's `pythonw.exe` launcher and the interpreter's own
    `pythonw.exe`. Kata's window appeared after 0.31 s, focus was kept, and no console window
    (classic, Windows Terminal or pseudo console) appeared within 2 s. run-kata: styles as
    before, rect 216x216 physical, `floor` gap 0.
  - **M5 step 5's crash probe under `pythonw.exe`** (no stdout or stderr), in Qt's test mode:
    exit code 1 after 1.09 s, through the venv's launcher too; one `crash.log` entry with the
    time and the traceback; no process left. The test folder `%LOCALAPPDATA%\qttest`, made by
    the probe, was removed; the real `crash.log` doesn't exist.
  - **run-kata launch:** focus kept; `settings ... fallbacks=none`, then `autostart on=False`;
    styles as before, rect 216x216 physical, `floor` gap 0.
  - A read-only scratchpad watcher notes `Run\Kata`, the mark and Kata's log lines, with the
    time, during the hand checks.

  Results so far: 412 tests pass under both profiles, and mypy, ruff and the format check are
  clean. No no-Qt module changed.
- **2026-12-09, step 3, hand checks round 1 (A–D and F):** the user: all pass. Task Manager
  lists the entry as **pythonw.exe** with **no publisher** (not "Python", as the plan guessed),
  Status Enabled. Matched against the watcher's timeline and the log:
  - **A:** `Run\Kata` appeared as a `REG_SZ` holding exactly the command above, with
    `menu item=autostart checked=True`. No mark.
  - **Task Manager writes a mark of its own:** opening Startup apps with Kata's entry there wrote
    `020000000000000000000000` (enabled), each of the three times. Disable wrote `03000000`
    followed by an 8-byte time. So 2 means enabled and 3 disabled, as step 1 inferred, now seen.
  - **B:** after Disable, the user saw Kata's menu unticked.
  - **C:** the tick deleted the mark (`mark: none`, then the `menu` line); Task Manager, reopened,
    wrote `02…` again and showed Enabled.
  - **D:** unticking removed both the Run value and the mark; Task Manager no longer listed Kata.
  - **F:** `4x`, `3x`, then `pause checked=True`. No `to=walk` from the pause to
    `pause checked=False` 50 s later; a walk 32 s after that.
  - Outside the script, during F's pause, Start with Windows was ticked and unticked once more,
    with Task Manager opened between; it left neither value behind.
- **2026-12-09, step 3, hand checks round 2 (E, sign-out and sign-in):** the user: pass. Kata
  appeared on its own about 30 s after the desktop showed, no console window was noticed, and
  its menu showed Start with Windows ticked. Matched against the timeline, the processes and
  run-kata:
  - **The tick:** `Run\Kata` written at 20:11:55 with the exact command, with its `menu` line.
  - **Signed out with Kata running:** the user forgot E's Quit. The log has no `quit` line and
    stops mid-routine at 20:12:40; Windows closed Kata at sign-out. No `crash.log` was written,
    and `settings.json` was unchanged.
  - **At sign-in:** the user signed in at 20:13 (`quser`). `explorer.exe` started at 20:13:04
    and, 14 s later, started the venv's `pythonw.exe` with the exact command as its child; the
    interpreter, also `pythonw.exe`, is the launcher's child. `Run\Kata` still held the command,
    with no mark.
  - **run-kata** (a report, not a launch, so no `focus` line): styles as before, rect 216x216
    physical, `floor` gap 0.
  - The watcher was stopped by the sign-out, as planned; its timeline was kept up to then.
  - Asked whether Task Manager could show Kata instead of pythonw.exe: not reliably before M8.
    The venv's `pythonw.exe` is signed by the Python Software Foundation and describes itself
    as "Python", yet Task Manager showed its file name and no publisher, so how it names an
    entry isn't known. Pointing the command at pip's `.venv\Scripts\kata.exe` was weighed and
    left: it would change the brief's choice, depends on an editable install, and M8 replaces
    it. Step 4 adds an M8 check of the name Task Manager shows for the packaged exe.
- **2026-12-09, step 4:** Docs brought in line with M6, each number they quote measured again:
  - **README:** the menu paragraph lists Start with Windows, and a new paragraph says what it
    does, how Task Manager's Disable and the tick work together, to untick it before moving or
    deleting the folder, and that Task Manager lists it as pythonw.exe with no publisher. The
    "What's here" table gains `autostart.py`, says what `platform/windows.py`, `app.py`,
    `menu.py` and `test_menu.py` now do, and counts ten tested no-Qt modules. Still true,
    re-measured: 7 animations at 48x48, the 16 ms tick, 180 seeded runs, nine milestones, CI on
    3.14 and 3.15, the 90% gate.
  - **run-kata's SKILL.md:** the `autostart` line, `menu item=autostart`, `autostart-not-set`
    and `autostart-not-read`; and gotchas: a Kata started at sign-in has no log and makes
    `--launch` refuse (its message checked in `inspect_kata.py`), it runs as two `pythonw.exe`
    processes, and what Task Manager writes in the registry.
  - **CLAUDE.md:** the Layout line for `platform/windows.py`, and the architecture rule, which
    now says Windows code sits behind small functions and classes, naming `UserRegistry`.
  - **BRIEF.md:** M6 ticked and cut to its goal, this plan and the choices it left open. M8's
    autostart line says the exe's path is already stored when packaged, and its hand checks gain
    Start with Windows in the exe and the name Task Manager shows for it.
  - **Memory:** the hand-checks note gained the sign-out round and the watcher; a new note says
    PowerShell 5.1 drops the quotes inside native arguments.
  - **Mutation run:** not repeated. `git diff --name-only f3cb379` lists no no-Qt module, so
    step 2's run stands.
  - A search for "greyed", "milestone 6" and the brief's old function names found only BRIEF's
    own note on the change.

  Results: 412 tests pass under both profiles. All eleven no-Qt modules are at 100% of lines and
  branches, and mypy, ruff and the format check are clean.
