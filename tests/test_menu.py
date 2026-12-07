"""The tray menu, headless: a fake pet, settings saved in pytest's tmp_path, and picks by trigger().

QAction.trigger() does what a click on the item does: a tick item flips its tick first, and then
the menu hears it. The menu opens with popup(), which returns at once, and each test closes what it
opens.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtGui import QAction, QCursor, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from kata.brain import State
from kata.menu import KataMenu, make_tray
from kata.settings import Settings, load


class FakePet:
    """Notes what the menu asks of it, and holds an order as the real window's brain does."""

    def __init__(self) -> None:
        self.ordered: State | None = None
        self.calls: list[tuple[str, object]] = []

    def sit(self) -> None:
        self.calls.append(("sit", None))
        self.ordered = State.SIT

    def sleep(self) -> None:
        self.calls.append(("sleep", None))
        self.ordered = State.SLEEP

    def carry_on(self) -> None:
        self.calls.append(("carry_on", None))
        self.ordered = None

    def pause(self, paused: bool) -> None:
        self.calls.append(("pause", paused))

    def rescale(self, scale: int) -> None:
        self.calls.append(("rescale", scale))

    def set_on_top(self, on: bool) -> None:
        self.calls.append(("set_on_top", on))


class Rig:
    """A KataMenu over a FakePet, saving to `path`, with a recording log and a quit counter."""

    def __init__(self, path: Path, settings: Settings | None = None) -> None:
        self.pet = FakePet()
        self.path = path
        self.logged: list[tuple[str, dict[str, object]]] = []
        self.quits = 0
        self.menu = KataMenu(self.pet, settings or Settings(), path, log=self.log, on_quit=self.quit)

    def log(self, event: str, **fields: object) -> None:
        self.logged.append((event, fields))

    def quit(self) -> None:
        self.quits += 1

    def sizes(self) -> QMenu:
        """The Size submenu."""
        found = self.menu.findChild(QMenu)
        assert isinstance(found, QMenu)
        return found

    def item(self, text: str) -> QAction:
        """The item with this text, in the menu or its Size submenu."""
        for action in self.menu.actions() + self.sizes().actions():
            if action.text() == text:
                return action
        raise LookupError(text)

    def pick(self, text: str) -> None:
        self.item(text).trigger()

    def open(self) -> None:
        """Open the menu, as a click on the tray or on Kata does, and close it again."""
        self.menu.popup(QCursor.pos())
        self.menu.close()

    def ticked(self, *texts: str) -> tuple[bool, ...]:
        return tuple(self.item(text).isChecked() for text in texts)

    def saved(self) -> Settings:
        """What the file holds: read whole, with nothing falling back to a default."""
        loaded = load(self.path)
        assert loaded.fallbacks == ()
        return loaded.settings

    def menu_lines(self) -> list[dict[str, object]]:
        return [fields for event, fields in self.logged if event == "menu"]


@pytest.fixture
def rig(app: QApplication, tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path / "settings.json")
    yield made
    made.menu.close()


def shown(menu: QMenu) -> list[tuple[str, bool, bool, bool]]:
    """Each item but the separators: its text, whether it can be ticked, is ticked, and is enabled."""
    return [
        (a.text(), a.isCheckable(), a.isChecked(), a.isEnabled())
        for a in menu.actions()
        if not a.isSeparator()
    ]


@pytest.mark.parametrize(
    ("settings", "size"),
    [(Settings(), "3x"), (Settings(scale=4, paused=True, on_top=False), "4x")],
    ids=["defaults", "others"],
)
def test_the_items_in_order_ticked_as_the_settings_say(
    app: QApplication, tmp_path: Path, settings: Settings, size: str
) -> None:
    rig = Rig(tmp_path / "settings.json", settings)
    assert shown(rig.menu) == [
        ("Pause wandering", True, settings.paused, True),
        ("Sit", True, False, True),
        ("Sleep", True, False, True),
        ("Size", False, False, True),
        ("Always on top", True, settings.on_top, True),
        ("Start with Windows", True, False, False),  # greyed out until milestone 6
        ("Quit", False, False, True),
    ]
    assert shown(rig.sizes()) == [(f"{scale}x", True, f"{scale}x" == size, True) for scale in (2, 3, 4)]
    assert not rig.path.exists()  # building the menu saves nothing


def test_pause_wandering_pauses_the_pet_and_saves_it(rig: Rig) -> None:
    rig.pick("Pause wandering")
    assert rig.pet.calls == [("pause", True)]
    assert rig.saved() == Settings(paused=True)
    rig.pick("Pause wandering")  # untick it
    assert rig.pet.calls[-1] == ("pause", False)
    assert rig.saved() == Settings(paused=False)


def test_a_size_rescales_the_pet_and_saves_it_and_moves_the_tick(rig: Rig) -> None:
    rig.pick("4x")
    assert rig.pet.calls == [("rescale", 4)]
    assert rig.saved() == Settings(scale=4)
    assert rig.ticked("2x", "3x", "4x") == (False, False, True)
    rig.pick("2x")
    assert rig.pet.calls[-1] == ("rescale", 2)
    assert rig.saved() == Settings(scale=2)
    assert rig.ticked("2x", "3x", "4x") == (True, False, False)


def test_picking_the_ticked_size_changes_nothing(rig: Rig) -> None:
    rig.pick("3x")
    assert rig.pet.calls == []
    assert not rig.path.exists()
    assert rig.ticked("2x", "3x", "4x") == (False, True, False)


def test_always_on_top_follows_the_pick_on_the_pet_and_in_the_file(rig: Rig) -> None:
    rig.pick("Always on top")
    assert rig.pet.calls == [("set_on_top", False)]
    assert rig.saved() == Settings(on_top=False)
    rig.pick("Always on top")
    assert rig.pet.calls[-1] == ("set_on_top", True)
    assert rig.saved() == Settings(on_top=True)


def test_sit_and_sleep_are_orders_for_the_pet_and_are_not_saved(rig: Rig) -> None:
    rig.pick("Sit")
    assert rig.ticked("Sit", "Sleep") == (True, False)
    rig.pick("Sleep")
    assert rig.ticked("Sit", "Sleep") == (False, True)  # one order replaces the other
    assert rig.pet.calls == [("sit", None), ("sleep", None)]
    assert not rig.path.exists()


def test_on_each_opening_the_sit_and_sleep_ticks_follow_the_pet_s_order(rig: Rig) -> None:
    # The order ends without the menu: a click on Kata, a grab, or a fall.
    for order, ticks in ((State.SLEEP, (False, True)), (State.SIT, (True, False)), (None, (False, False))):
        rig.pet.ordered = order
        rig.open()
        assert rig.ticked("Sit", "Sleep") == ticks


@pytest.mark.parametrize(("order", "text"), [(State.SIT, "Sit"), (State.SLEEP, "Sleep")])
def test_picking_a_ticked_sit_or_sleep_lets_kata_carry_on(rig: Rig, order: State, text: str) -> None:
    rig.pet.ordered = order
    rig.open()
    rig.pick(text)
    assert rig.pet.calls == [("carry_on", None)]
    assert rig.ticked("Sit", "Sleep") == (False, False)


def test_a_save_that_fails_is_logged_and_the_change_still_takes_effect(
    app: QApplication, tmp_path: Path
) -> None:
    (tmp_path / "Kata").write_text("a file where the folder should be", encoding="utf-8")
    rig = Rig(tmp_path / "Kata" / "settings.json")
    rig.pick("Pause wandering")
    assert rig.pet.calls == [("pause", True)]
    assert rig.ticked("Pause wandering") == (True,)
    assert rig.logged[-1] == ("settings-not-saved", {"error": "FileExistsError"})
    (tmp_path / "Kata").unlink()  # now the folder can be made, and the next change saves both
    rig.pick("Always on top")
    assert rig.saved() == Settings(paused=True, on_top=False)


def test_each_pick_logs_a_menu_line_and_quit_quits(rig: Rig) -> None:
    for text in ("Pause wandering", "Sit", "Sleep", "4x", "Always on top", "Sleep", "Quit"):
        rig.pick(text)
    assert rig.menu_lines() == [
        {"item": "pause", "checked": True},
        {"item": "sit", "checked": True},
        {"item": "sleep", "checked": True},
        {"item": "4x", "checked": True},
        {"item": "on-top", "checked": False},
        {"item": "sleep", "checked": False},  # it was ticked: Kata carries on
        {"item": "quit", "checked": False},
    ]
    assert rig.quits == 1


def test_the_tray_icon_says_kata_and_a_left_click_opens_the_menu_at_the_pointer(rig: Rig) -> None:
    image = QPixmap(24, 24)
    image.fill()
    icon = QIcon(image)
    tray = make_tray(rig.menu, icon)
    assert (tray.toolTip(), tray.icon().cacheKey()) == ("Kata", icon.cacheKey())
    assert tray.contextMenu() is rig.menu  # Qt opens it on a right-click
    tray.activated.emit(QSystemTrayIcon.ActivationReason.Context)
    assert not rig.menu.isVisible()  # not opened a second time by Kata
    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)  # a left-click
    assert (rig.menu.isVisible(), rig.menu.pos()) == (True, QCursor.pos())
