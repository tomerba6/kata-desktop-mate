"""kata.crashlog: a sys.excepthook that leaves a trace in a file, without Qt.

The tests never install the hook: they build it, call it the way Python would, with an exception
that was really raised, and read the file it wrote in pytest's tmp_path. The clock is fixed, and
the "previous hook" and `then` are recorders, so the order of the calls shows.
"""

from __future__ import annotations

import traceback
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import TracebackType

import pytest

from kata.crashlog import ExceptHook, make_hook

WHEN = datetime(2026, 12, 6, 14, 3, 22, 750_000, tzinfo=timezone(timedelta(hours=2)))
HEADER = "\n=== Kata crashed at 2026-12-06 14:03:22+02:00 ===\n"

type Caught = tuple[type[BaseException], BaseException, TracebackType | None]


def explode() -> None:
    raise RuntimeError("the tick went wrong")


def crash(problem: BaseException | None = None) -> Caught:
    """An exception as Python hands it to sys.excepthook: raised for real, with its traceback."""
    try:
        if problem is None:
            explode()
        else:
            raise problem
    except BaseException as error:  # noqa: B036 (any crash at all is what the hook gets)
        return type(error), error, error.__traceback__
    raise AssertionError("nothing was raised")


class Recorder:
    """Stands in for the previous hook and for `then`, noting each call in one shared list."""

    def __init__(self) -> None:
        self.calls: list[tuple[object, ...]] = []

    def previous(self, kind: type[BaseException], error: BaseException, tb: TracebackType | None) -> None:
        self.calls.append(("previous", kind, error, tb))

    def then(self) -> None:
        self.calls.append(("then",))


def hook_at(path: Path, recorder: Recorder, clock: datetime = WHEN) -> ExceptHook:
    return make_hook(path, lambda: clock, recorder.previous, recorder.then)


def test_an_entry_has_the_time_to_the_second_and_the_whole_traceback(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    caught = crash()
    hook_at(path, Recorder())(*caught)
    text = path.read_text(encoding="utf-8")
    assert text == HEADER + "".join(traceback.format_exception(caught[1]))
    # Whole: from the first line down to the one that raised, and the message.
    assert "Traceback (most recent call last):" in text
    assert "in crash" in text and "in explode" in text
    assert 'raise RuntimeError("the tick went wrong")' in text
    assert text.endswith("RuntimeError: the tick went wrong\n")


def test_an_entry_keeps_the_cause_of_a_chained_exception(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    try:
        explode()
    except RuntimeError as cause:
        caught = crash(ValueError("while handling the tick"))
        caught[1].__cause__ = cause
    hook_at(path, Recorder())(*caught)
    text = path.read_text(encoding="utf-8")
    assert "RuntimeError: the tick went wrong" in text
    assert "The above exception was the direct cause of the following exception" in text
    assert text.endswith("ValueError: while handling the tick\n")


def test_a_clock_in_utc_says_so(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    hook_at(path, Recorder(), clock=datetime(2026, 12, 6, 12, 3, 22, tzinfo=UTC))(*crash())
    header = "\n=== Kata crashed at 2026-12-06 12:03:22+00:00 ===\n"
    assert path.read_text(encoding="utf-8").startswith(header)


def test_entries_are_appended_in_order_and_the_first_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    first, second = crash(), crash(KeyError("frames"))
    hook = hook_at(path, Recorder())
    hook(*first)
    hook(*second)
    text = path.read_text(encoding="utf-8")
    assert text == (
        HEADER
        + "".join(traceback.format_exception(first[1]))
        + HEADER
        + "".join(traceback.format_exception(second[1]))
    )


def test_text_already_in_the_file_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    path.write_text("an older entry\n", encoding="utf-8")
    hook_at(path, Recorder())(*crash())
    assert path.read_text(encoding="utf-8").startswith("an older entry\n" + HEADER)


def test_a_missing_folder_is_made(tmp_path: Path) -> None:
    path = tmp_path / "Kata" / "deeper" / "crash.log"
    hook_at(path, Recorder())(*crash())
    assert path.read_text(encoding="utf-8").startswith(HEADER)


def test_the_previous_hook_gets_the_same_crash_then_then_runs(tmp_path: Path) -> None:
    recorder = Recorder()
    caught = crash()
    hook_at(tmp_path / "crash.log", recorder)(*caught)
    assert recorder.calls == [("previous", *caught), ("then",)]


def test_a_write_that_fails_is_swallowed_and_the_rest_still_runs(tmp_path: Path) -> None:
    path = tmp_path / "crash.log"
    path.mkdir()  # a folder where the file should be: opening it fails
    recorder = Recorder()
    caught = crash()
    hook_at(path, recorder)(*caught)
    assert recorder.calls == [("previous", *caught), ("then",)]


def test_a_folder_that_cannot_be_made_is_swallowed_too(tmp_path: Path) -> None:
    blocker = tmp_path / "Kata"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    recorder = Recorder()
    hook_at(blocker / "crash.log", recorder)(*crash())
    assert [call[0] for call in recorder.calls] == ["previous", "then"]


def test_a_clock_that_fails_is_swallowed_and_the_rest_still_runs(tmp_path: Path) -> None:
    def broken_clock() -> datetime:
        raise OSError("no time")

    recorder = Recorder()
    path = tmp_path / "crash.log"
    make_hook(path, broken_clock, recorder.previous, recorder.then)(*crash())
    assert [call[0] for call in recorder.calls] == ["previous", "then"]
    assert not path.exists()  # nothing half-written


def test_then_runs_even_when_the_previous_hook_fails_whose_error_is_not_hidden(tmp_path: Path) -> None:
    ran: list[str] = []

    def failing(kind: type[BaseException], error: BaseException, tb: TracebackType | None) -> None:
        raise ValueError("the previous hook broke")

    hook = make_hook(tmp_path / "crash.log", lambda: WHEN, failing, lambda: ran.append("then"))
    with pytest.raises(ValueError, match="previous hook broke"):
        hook(*crash())
    assert ran == ["then"]
    assert (tmp_path / "crash.log").read_text(encoding="utf-8").startswith(HEADER)
