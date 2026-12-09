"""Kata's menu: the tray icon and a right-click on Kata open the same one.

Its items: Pause wandering, Sit, Sleep, Size (2x, 3x, 4x), Always on top, Start with Windows and
Quit. KataMenu works on the pet through Pet, and on Start with Windows through Switch: two small
Protocols that PetWindow and kata.autostart.Autostart fit, so the tests drive it with fakes.

Pause wandering, Size and Always on top are settings (kata.settings). A pick is carried out on the
pet, and then the settings are saved at once, so a crash or a kill keeps them. A save that fails
is logged as `settings-not-saved` and the change stays in effect; the next save writes it too.
Their ticks start from the settings the menu is built with, and follow each pick. Picking the
size already ticked changes nothing.

Sit and Sleep are orders for this run, never saved. Each is ticked while its order is in force,
read from the pet whenever the menu opens and after each pick, since a click on Kata, a grab or a
fall ends an order without the menu. Picking a ticked one lets Kata carry on.

Start with Windows is neither: the registry is its record (kata.autostart). It is ticked when
Windows will start Kata at sign-in, read afresh when the menu is built, whenever it opens and
after each pick, so a change made in Task Manager shows. Picking it turns that on or off. If the
registry refuses, `autostart-not-set` or `autostart-not-read` is logged with the error's class,
Kata carries on, and the tick shows what can be read: unticked when nothing can.

Each pick logs a `menu` line, with the item and the tick it asked for, before it is carried out,
so it comes before any `state` line it causes.

make_tray() puts the menu on a tray icon with the tooltip "Kata". Qt opens the menu itself on a
right-click; a left-click opens it too, at the pointer.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from PySide6.QtGui import QAction, QActionGroup, QCursor, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from kata.brain import State
from kata.settings import SCALES, Settings, save
from kata.window import Log


class Pet(Protocol):
    """What the menu asks of Kata's window."""

    @property
    def ordered(self) -> State | None: ...

    def sit(self) -> None: ...

    def sleep(self) -> None: ...

    def carry_on(self) -> None: ...

    def pause(self, paused: bool) -> None: ...

    def rescale(self, scale: int) -> None: ...

    def set_on_top(self, on: bool) -> None: ...


class Switch(Protocol):
    """What the menu asks of Start with Windows (kata.autostart.Autostart)."""

    def enabled(self) -> bool: ...

    def turn(self, on: bool) -> None: ...


class KataMenu(QMenu):
    def __init__(
        self,
        pet: Pet,
        settings: Settings,
        path: Path,
        *,
        log: Log,
        on_quit: Callable[[], None],
        autostart: Switch,
    ) -> None:
        super().__init__()
        self.pet = pet
        self.settings = settings
        self.path = path  # where the settings are saved
        self.log = log
        self.on_quit = on_quit
        self.autostart = autostart

        self.pause_item = self.tick_item("Pause wandering", settings.paused, self.pick_pause)
        self.sit_item = self.tick_item("Sit", False, self.pick_sit)
        self.sleep_item = self.tick_item("Sleep", False, self.pick_sleep)
        self.addSeparator()
        sizes = self.addMenu("Size")
        group = QActionGroup(sizes)  # exclusive: one size ticked at a time
        for scale in SCALES:
            item = sizes.addAction(f"{scale}x")
            item.setCheckable(True)
            item.setChecked(scale == settings.scale)
            item.setData(scale)
            group.addAction(item)
        group.triggered.connect(self.pick_size)
        self.tick_item("Always on top", settings.on_top, self.pick_on_top)
        self.autostart_item = self.tick_item("Start with Windows", self.started(), self.pick_autostart)
        self.addSeparator()
        self.addAction("Quit").triggered.connect(self.pick_quit)
        self.aboutToShow.connect(self.follow_pet)
        self.aboutToShow.connect(self.follow_autostart)

    def tick_item(self, text: str, ticked: bool, picked: Callable[[bool], None]) -> QAction:
        """Add an item with a tick, which calls `picked` with the tick the pick left it."""
        item = self.addAction(text)
        item.setCheckable(True)
        item.setChecked(ticked)
        item.triggered.connect(picked)
        return item

    def pick_pause(self, checked: bool) -> None:
        self.log("menu", item="pause", checked=checked)
        self.pet.pause(checked)
        self.keep(dataclasses.replace(self.settings, paused=checked))

    def pick_size(self, item: QAction) -> None:
        self.log("menu", item=item.text(), checked=item.isChecked())
        scale = int(item.data())
        if scale == self.settings.scale:
            return
        self.pet.rescale(scale)
        self.keep(dataclasses.replace(self.settings, scale=scale))

    def pick_on_top(self, checked: bool) -> None:
        self.log("menu", item="on-top", checked=checked)
        self.pet.set_on_top(checked)
        self.keep(dataclasses.replace(self.settings, on_top=checked))

    def pick_sit(self, checked: bool) -> None:
        self.order("sit", checked, State.SIT, self.pet.sit)

    def pick_sleep(self, checked: bool) -> None:
        self.order("sleep", checked, State.SLEEP, self.pet.sleep)

    def pick_autostart(self, checked: bool) -> None:
        self.log("menu", item="autostart", checked=checked)
        try:
            self.autostart.turn(checked)
        except OSError as error:
            self.log("autostart-not-set", error=type(error).__name__)
        self.follow_autostart()

    def pick_quit(self, checked: bool) -> None:
        self.log("menu", item="quit", checked=checked)
        self.on_quit()

    def order(self, name: str, checked: bool, state: State, give: Callable[[], None]) -> None:
        """Give Kata the order, or, if it is the one in force, let Kata carry on."""
        self.log("menu", item=name, checked=checked)
        if self.pet.ordered is state:
            self.pet.carry_on()
        else:
            give()
        self.follow_pet()

    def follow_pet(self) -> None:
        """Tick Sit or Sleep while that order is in force, and neither otherwise."""
        self.sit_item.setChecked(self.pet.ordered is State.SIT)
        self.sleep_item.setChecked(self.pet.ordered is State.SLEEP)

    def follow_autostart(self) -> None:
        """Tick Start with Windows when Windows will start Kata, as the registry says now."""
        self.autostart_item.setChecked(self.started())

    def started(self) -> bool:
        """Whether Windows will start Kata at sign-in. False, and logged, if that can't be read."""
        try:
            return self.autostart.enabled()
        except OSError as error:
            self.log("autostart-not-read", error=type(error).__name__)
            return False

    def keep(self, settings: Settings) -> None:
        """Take on the changed settings, and save them at once."""
        self.settings = settings
        try:
            save(self.settings, self.path)
        except OSError as error:
            self.log("settings-not-saved", error=type(error).__name__)


def make_tray(menu: QMenu, icon: QIcon) -> QSystemTrayIcon:
    """A tray icon showing `icon`, with the tooltip "Kata", that opens `menu` on either click."""
    tray = QSystemTrayIcon(icon)
    tray.setToolTip("Kata")
    tray.setContextMenu(menu)  # Qt opens it on a right-click

    def clicked(reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # a left-click
            menu.popup(QCursor.pos())

    tray.activated.connect(clicked)
    return tray
