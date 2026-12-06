"""PetWindow driven headless: Qt's offscreen platform, a fake clock and made-up mouse events.

conftest.py puts Qt on its offscreen platform, so no window appears. The tests call tick()
themselves, the way the window's timer would, and the fake clock moves on only when a test runs
ticks, so time is exactly what the test says. A tick is 1/64 s, which floats hold exactly, so a
300 px drop at gravity 2400 lands on exactly the 32nd tick (½ × 2400 × 0.5² = 300).

Mouse positions are screen positions, as Qt's globalPosition() gives them. The desktop is made up:
one screen whose usable area starts at (37, 23), not (0, 0), so a mix-up between x and y, or
between the area and the window, shows.

Kata's brain stays idle unless a test gives it other behaviour (STAY_IDLE), so wandering doesn't
move Kata under the tests about carrying it. A walk's direction is a coin, so the walking tests
start Kata at an end of its range, where it heads away whatever the coin says.

A click hops Kata for as long as the `happy` animation lasts, read from the sheet (HOP_TICKS).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QContextMenuEvent, QImage, QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication, QMenu

from kata.body import Body, PhysicsConfig
from kata.brain import BehaviourConfig, Brain, Facing, State
from kata.geometry import Rect, feet_bounds, mirrored_anchor, window_origin
from kata.sheet import read_sheet_info, walk_speed
from kata.sprites import load_frames, mirrored
from kata.window import Desktop, PetWindow, to_rect

type Point = tuple[float, float]

SHEET = read_sheet_info()
SCALE = 3
SPEED = walk_speed(SHEET, SCALE)  # 45 per s
# The tests' own numbers, so tuning the app's defaults doesn't break them.
PHYSICS = PhysicsConfig(gravity=2400.0, max_fall_speed=2400.0, max_throw_speed=1500.0, release_window=0.08)
STAY_IDLE = BehaviourConfig(idle_time=(1000.0, 1000.0))  # longer than any test here
# Idle for half a second (32 ticks), then walk for longer than any test here.
WALK_SOON = BehaviourConfig(idle_time=(0.5, 0.5), walk_time=(1000.0, 1000.0), after_idle=((State.WALK, 1.0),))
AREA = Rect(37, 23, 1280, 697)  # the floor is row 720
FLOOR = 720
START = (611.4, 720.0)  # Kata's feet, standing on the floor
WALK_ENDS = feet_bounds(AREA, SHEET, SCALE)  # the feet walk from 109 to 1245
TICK = 1 / 64
HOP = SHEET.animations["happy"]
HOP_TICKS = math.ceil(HOP.frames / HOP.fps / TICK)  # 43 today: 8 frames at 12 fps
LEFT = Qt.MouseButton.LeftButton
RIGHT = Qt.MouseButton.RightButton
NO_BUTTON = Qt.MouseButton.NoButton
BIG = 4  # the size the rescaling tests go to
ON_TOP = Qt.WindowType.WindowStaysOnTopHint


class Rig:
    """A PetWindow with a fake clock, a made-up desktop, a recording log, and a mouse."""

    def __init__(
        self,
        physics: PhysicsConfig = PHYSICS,
        behaviour: BehaviourConfig = STAY_IDLE,
        start: Point = START,
        area: Rect = AREA,
        seed: int = 0,
        *,
        shown: bool = True,
    ) -> None:
        self.now = 10.0
        self.desktop = Desktop(area=area, screens=(area,))
        self.logged: list[tuple[str, dict[str, object]]] = []
        self.clicks = 0
        self.window = PetWindow(
            load_frames(SHEET, SCALE),
            SHEET,
            SCALE,
            Body(*start, physics),
            Brain(behaviour, SPEED, random.Random(seed)),
            clock=lambda: self.now,
            desktop=lambda: self.desktop,
            log=self.log,
        )
        self.window.clicked.connect(self.count_click)
        if shown:
            self.window.show()

    def log(self, event: str, **fields: object) -> None:
        self.logged.append((event, fields))

    def count_click(self) -> None:
        self.clicks += 1

    def animation(self) -> str:
        return self.window.animator.animation.name

    def facing(self) -> Facing:
        return self.window.brain.facing

    def drawn_from(self, facing: Facing) -> bool:
        """Whether the frame the window draws now is the current frame of `facing`'s set."""
        frame = self.window.frames[facing][self.animation()][self.window.animator.frame]
        return self.window.frame() is frame

    def scruff(self) -> Point:
        """Where the scruff is on screen now: the middle of held's anchor pixel, scaled up.

        Facing left, the frames are flipped, and the scruff with them.
        """
        anchor = SHEET.animations["held"].anchor
        assert anchor is not None
        if self.facing() is Facing.LEFT:
            anchor = mirrored_anchor(anchor, SHEET)
        scale = self.window.scale  # SCALE, unless a test rescaled the window
        return (
            self.window.x() + anchor[0] * scale + scale // 2,
            self.window.y() + anchor[1] * scale + scale // 2,
        )

    def states(self) -> list[tuple[object, object, object]]:
        """The `state` log lines so far: from, to, facing."""
        return [(f["from"], f["to"], f["facing"]) for event, f in self.logged if event == "state"]

    def others(self) -> list[str]:
        """The names of the log lines that aren't `state` lines."""
        return [event for event, _ in self.logged if event != "state"]

    def run(self, ticks: int) -> None:
        """Let `ticks` ticks of the window's timer go by."""
        for _ in range(ticks):
            self.now += TICK
            self.window.tick()

    def press(self, at: Point, button: Qt.MouseButton = LEFT) -> None:
        self._send(QEvent.Type.MouseButtonPress, at, button, button)

    def move(self, at: Point, buttons: Qt.MouseButton = LEFT) -> None:
        self._send(QEvent.Type.MouseMove, at, NO_BUTTON, buttons)

    def release(self, at: Point, button: Qt.MouseButton = LEFT) -> None:
        self._send(QEvent.Type.MouseButtonRelease, at, button, NO_BUTTON)

    def double_click(self, at: Point) -> None:
        """What Qt sends in place of the press, for the second of two quick clicks."""
        self._send(QEvent.Type.MouseButtonDblClick, at, LEFT, LEFT)

    def click(self) -> None:
        """A quick click on the scruff: a press, then a release in the same place."""
        at = self.scruff()
        self.press(at)
        self.release(at)

    def _send(self, kind: QEvent.Type, at: Point, button: Qt.MouseButton, buttons: Qt.MouseButton) -> None:
        local = QPointF(at[0] - self.window.x(), at[1] - self.window.y())
        event = QMouseEvent(kind, local, QPointF(*at), button, buttons, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(self.window, event)


@pytest.fixture
def kata(app: QApplication) -> Iterator[Rig]:
    rig = Rig()
    yield rig
    rig.window.close()


def on_floor(x: int) -> QPoint:
    """The window's top-left corner with the feet at column x on the floor."""
    return QPoint(*window_origin((x, FLOOR), SHEET, SCALE))


def lift(kata: Rig, height: float) -> Point:
    """Press on the scruff, a little right of its middle, and lift Kata by `height`."""
    x, y = kata.scruff()
    kata.press((x + 0.4, y))
    kata.run(1)
    above = (x + 0.4, y - height)
    kata.move(above)
    return above


def test_a_qrect_becomes_a_rect_by_its_width_and_height() -> None:
    # QRect.right() and bottom() are a column and a row short; the floor maths needs w and h.
    assert to_rect(QRect(37, 23, 1280, 697)) == Rect(37, 23, 1280, 697)


def test_kata_starts_where_its_body_stands(kata: Rig) -> None:
    assert kata.window.pos() == on_floor(611)
    assert kata.animation() == "idle"


def test_carrying_kata_by_the_scruff_moves_the_window_with_the_pointer(kata: Rig) -> None:
    start = kata.window.pos()
    x, y = kata.scruff()
    kata.press((x + 0.4, y))
    kata.run(1)
    kata.move((x + 50.4, y))
    # It moves on the mouse event itself, not on the next tick.
    assert kata.window.pos() == start + QPoint(50, 0)
    assert kata.animation() == "held"
    kata.run(1)
    kata.move((x + 50.4, y - 100))
    assert kata.window.pos() == start + QPoint(50, -100)
    kata.run(30)  # held up there, it doesn't fall
    assert kata.window.pos() == start + QPoint(50, -100)
    assert kata.animation() == "held"


def test_a_press_and_release_in_place_is_a_click_and_kata_stays_put(kata: Rig) -> None:
    start = kata.window.pos()
    x, y = kata.scruff()
    nearly = QApplication.startDragDistance() - 1  # counted sideways plus up and down
    kata.press((x, y))
    kata.run(1)
    kata.move((x + nearly - 4, y + 4))
    kata.run(3)
    kata.release((x + nearly - 4, y + 4))
    kata.run(30)
    assert kata.clicks == 1
    assert kata.window.pos() == start
    assert kata.animation() == "happy"  # the hop, which lasts longer than 30 ticks
    kata.run(HOP_TICKS - 30)
    assert kata.window.pos() == start
    assert kata.animation() == "idle"
    assert kata.others() == ["click"]


def test_a_drop_falls_straight_down_lands_on_the_floor_then_plays_idle(kata: Rig) -> None:
    start_x = kata.window.x()
    above = lift(kata, 300)
    kata.run(32)  # held still for half a second, then let go: no speed
    kata.release(above)
    assert kata.animation() == "fall"
    for _ in range(31):
        kata.run(1)
        assert kata.window.x() == start_x
        assert kata.animation() == "fall"
    assert kata.window.y() < on_floor(611).y()
    kata.run(1)  # the 32nd tick: 0.5 s, when a 300 px drop lands
    assert kata.window.pos() == on_floor(611)
    assert kata.animation() == "idle"


def test_a_flick_carries_kata_as_far_as_the_pointer_was_moving(kata: Rig) -> None:
    x, y = lift(kata, 300)
    for k in range(1, 7):  # 10 px right each tick: 640 px/s
        kata.run(1)
        kata.move((x + 10 * k, y))
    kata.release((x + 10 * k, y))  # let go at 611.4 + 60 = 671.4
    kata.run(32)  # 0.5 s of fall, 320 px further right
    assert kata.window.pos() == on_floor(991)  # 991.4, rounded
    assert kata.animation() == "idle"


def test_a_hard_flick_stops_at_the_screen_edge(kata: Rig) -> None:
    x, y = lift(kata, 300)
    for k in range(1, 7):  # 20 px right each tick: 1280 px/s, enough to fly 640 px
        kata.run(1)
        kata.move((x + 20 * k, y))
    kata.release((x + 20 * k, y))
    kata.run(32)
    assert kata.window.x() + kata.window.width() == AREA.x + AREA.w
    assert kata.window.y() == on_floor(611).y()
    assert kata.animation() == "idle"


def test_a_falling_kata_is_caught_by_a_press_and_a_move(kata: Rig) -> None:
    above = lift(kata, 300)
    kata.run(32)
    kata.release(above)
    kata.run(10)
    assert kata.animation() == "fall"
    before = kata.window.pos()
    x, y = kata.scruff()
    kata.press((x, y))
    kata.run(1)
    assert kata.window.y() > before.y()  # a press alone doesn't stop the fall
    kata.move((x + 20, y))  # a drag: the scruff jumps back under the pointer
    assert kata.window.pos() == before + QPoint(20, 0)
    assert kata.animation() == "held"
    assert kata.logged[-1][0] == "grab"
    kata.run(30)
    assert kata.window.pos() == before + QPoint(20, 0)  # held in mid-air, not falling


def test_dragging_past_the_screen_edges_keeps_the_window_on_the_desktop(kata: Rig) -> None:
    x, y = kata.scruff()
    kata.press((x, y))
    kata.run(1)
    kata.move((-400.3, y))
    assert kata.window.x() == AREA.x
    kata.run(1)
    kata.move((-400.3, -250.6))
    assert kata.window.pos() == QPoint(AREA.x, AREA.y)
    kata.run(1)
    kata.move((2000.2, -250.6))
    assert kata.window.x() + kata.window.width() == AREA.x + AREA.w
    assert kata.window.y() == AREA.y
    kata.run(1)
    kata.move((2000.2, 1500.7))  # the feet stop on the floor
    assert kata.window.x() + kata.window.width() == AREA.x + AREA.w
    assert kata.window.y() == on_floor(611).y()


def test_a_right_button_press_does_not_start_a_drag(kata: Rig) -> None:
    start = kata.window.pos()
    x, y = kata.scruff()
    kata.press((x, y), RIGHT)
    kata.run(1)
    kata.move((x + 50, y), RIGHT)
    kata.run(1)
    kata.release((x + 50, y), RIGHT)
    kata.run(30)
    assert kata.window.pos() == start
    assert kata.animation() == "idle"
    assert kata.clicks == 0
    assert kata.logged == []


def test_a_move_with_no_button_down_counts_as_the_release(kata: Rig) -> None:
    # The release went to another window, after Alt+Tab for example. Held still first, since
    # the lift itself, 300 px in one tick, would count as a fast throw upwards.
    above = lift(kata, 300)
    kata.run(32)
    kata.move(above, NO_BUTTON)
    assert kata.animation() == "fall"
    kata.run(32)
    assert kata.window.pos() == on_floor(611)
    assert kata.animation() == "idle"


def test_a_floor_that_rises_lifts_kata_onto_it(kata: Rig) -> None:
    shorter = Rect(AREA.x, AREA.y, AREA.w, AREA.h - 20)  # a taskbar appears: the floor is row 700
    kata.desktop = Desktop(area=shorter, screens=(shorter,))
    kata.run(1)
    assert kata.window.pos() == on_floor(611) - QPoint(0, 20)


def test_the_apps_own_physics_numbers_carry_and_drop_kata(app: QApplication) -> None:
    # Every other test uses PHYSICS. This one uses the defaults app.py runs with, so a default that
    # breaks carrying fails here: a negative release window, for one, makes Grip lose every sample.
    kata = Rig(PhysicsConfig())
    try:
        x, y = lift(kata, 300)
        for k in range(1, 4):
            kata.run(1)
            kata.move((x + 10 * k, y))
        assert kata.window.pos() == on_floor(641) - QPoint(0, 300)  # 611.4 + 30, and lifted
        kata.run(32)  # held still, so the drop has no speed
        kata.release((x + 30, y))
        kata.run(64)  # a second: plenty for a 300 px drop
        assert kata.window.pos() == on_floor(641)
        assert kata.animation() == "idle"
        assert kata.others() == ["grab", "release", "landed"]
    finally:
        kata.window.close()


def test_the_log_records_the_grab_the_release_and_the_landing(kata: Rig) -> None:
    above = lift(kata, 300)
    kata.run(32)
    kata.release(above)
    kata.run(32)
    bounds = feet_bounds(AREA, SHEET, SCALE)
    edges = (bounds.left, bounds.right, bounds.top)
    assert [(event, fields) for event, fields in kata.logged if event != "state"] == [
        ("grab", {"feet": (611.4, 420.0), "floor": FLOOR, "bounds": edges}),
        ("release", {"feet": (611.4, 420.0), "speed": (0.0, 0.0), "floor": FLOOR, "bounds": edges}),
        ("landed", {"feet": (611.4, 720.0), "floor": FLOOR}),
    ]


# --- The brain drives it --------------------------------------------------------------------


@pytest.fixture
def make(app: QApplication) -> Iterator[Callable[..., Rig]]:
    """Build Rigs with other behaviour, starting places or desktops; all closed afterwards."""
    made: list[Rig] = []

    def build(
        behaviour: BehaviourConfig = STAY_IDLE, start: Point = START, area: Rect = AREA, seed: int = 0
    ) -> Rig:
        rig = Rig(behaviour=behaviour, start=start, area=area, seed=seed)
        made.append(rig)
        return rig

    yield build
    for rig in made:
        rig.window.close()


def test_left_alone_kata_walks_at_the_sheet_s_speed(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.left, FLOOR))
    kata.run(31)
    assert kata.animation() == "idle"
    kata.run(1)  # half a second: the idle is over
    assert (kata.animation(), kata.facing()) == ("walk", Facing.RIGHT)  # away from the left end
    x, where = kata.window.body.x, kata.window.pos()
    kata.run(64)
    assert kata.window.body.x == x + SPEED  # 45 px in a second, to the last bit
    assert kata.window.pos() == where + QPoint(45, 0)
    assert kata.drawn_from(Facing.RIGHT)


def test_at_the_end_of_its_range_kata_turns_and_the_frames_mirror_in_place(
    make: Callable[..., Rig],
) -> None:
    narrow = Rect(37, 23, 400, 697)  # the feet walk from 109 to 365
    kata = make(behaviour=WALK_SOON, start=(109.0, FLOOR), area=narrow)
    kata.run(32)
    assert kata.facing() is Facing.RIGHT
    before = kata.window.pos()
    for _ in range(64 * 10):  # 256 px at 45 per s takes under 6 s
        before = kata.window.pos()
        kata.run(1)
        if kata.facing() is Facing.LEFT:
            break
    assert (kata.animation(), kata.facing()) == ("walk", Facing.LEFT)
    assert before.x() == 365 - 72  # it had reached the end
    assert abs(kata.window.x() - before.x()) <= 1  # one tick of walking: no jump as it turns
    assert kata.drawn_from(Facing.LEFT)
    assert kata.states()[-1] == ("walk", "walk", "left")  # a turn gets a log line too


def test_picked_up_facing_left_it_dangles_mirrored_by_its_own_scruff(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.right, FLOOR))  # its walk heads left
    kata.run(32 + 16)
    assert (kata.animation(), kata.facing()) == ("walk", Facing.LEFT)
    where = kata.window.pos()
    x, y = kata.scruff()
    kata.press((x, y))
    kata.move((x - 50, y))  # at the same instant, so it doesn't walk in between
    assert kata.window.pos() == where - QPoint(50, 0)  # the flipped scruff stayed under the pointer
    assert (kata.animation(), kata.facing()) == ("held", Facing.LEFT)
    assert kata.drawn_from(Facing.LEFT)


def test_thrown_left_kata_faces_left_and_lands_that_way(kata: Rig) -> None:
    x, y = lift(kata, 300)
    for k in range(1, 7):  # 10 px left each tick: 640 px/s
        kata.run(1)
        kata.move((x - 10 * k, y))
    assert kata.facing() is Facing.RIGHT  # carried, it faces the way it did
    kata.release((x - 60, y))
    assert (kata.animation(), kata.facing()) == ("fall", Facing.LEFT)
    assert kata.drawn_from(Facing.LEFT)
    kata.run(32)
    assert (kata.animation(), kata.facing()) == ("idle", Facing.LEFT)


def test_a_click_on_a_sleeping_kata_wakes_it(make: Callable[..., Rig]) -> None:
    nap_soon = BehaviourConfig(
        idle_time=(0.5, 0.5),
        sit_time=(0.5, 0.5),
        sleep_time=(1000.0, 1000.0),
        sleep_after=0.0,
        after_idle=((State.SIT, 1.0),),
    )
    kata = make(behaviour=nap_soon)
    kata.run(64)  # half a second idle, half a second sitting, then a nap
    assert kata.animation() == "sleep"
    x, y = kata.scruff()
    kata.press((x, y))
    kata.run(1)
    kata.release((x, y))
    assert kata.animation() == "idle"  # awake, with no hop
    assert kata.clicks == 1
    kata.run(1)
    kata.click()  # the next click hops
    assert kata.animation() == "happy"
    kata.run(HOP_TICKS)
    assert kata.animation() == "idle"
    assert kata.states()[-3:] == [
        ("sleep", "idle", "right"),
        ("idle", "happy", "right"),
        ("happy", "idle", "right"),
    ]


def test_a_floor_dropping_away_drops_kata_and_it_lands_idle(kata: Rig) -> None:
    taller = Rect(AREA.x, AREA.y, AREA.w, AREA.h + 50)  # the taskbar hides: the floor drops to 770
    kata.desktop = Desktop(area=taller, screens=(taller,))
    kata.run(1)
    assert kata.animation() == "fall"
    kata.run(64)
    assert kata.window.pos() == on_floor(611) + QPoint(0, 50)
    assert kata.animation() == "idle"
    assert kata.states() == [("idle", "fall", "right"), ("fall", "idle", "right")]


def test_each_change_of_state_gets_a_log_line(kata: Rig) -> None:
    above = lift(kata, 300)
    kata.run(32)
    kata.release(above)
    kata.run(32)
    assert kata.states() == [("idle", "held", "right"), ("held", "fall", "right"), ("fall", "idle", "right")]
    grabbed = next(fields for event, fields in kata.logged if event == "state")
    assert grabbed["feet"] == (611.4, 420.0)  # where the scruff put the feet


# --- A click: a hop ---------------------------------------------------------------------------


def test_a_click_gives_one_hop_on_the_spot_then_kata_stands_idle_again(kata: Rig) -> None:
    start = kata.window.pos()
    kata.click()
    assert (kata.animation(), kata.window.animator.frame) == ("happy", 0)
    for _ in range(HOP_TICKS - 1):
        kata.run(1)
        assert (kata.animation(), kata.window.pos()) == ("happy", start)
    kata.run(1)  # the hop's last frame has had its time
    assert (kata.animation(), kata.window.pos()) == ("idle", start)
    assert kata.logged[0][0] == "click"
    assert kata.states() == [("idle", "happy", "right"), ("happy", "idle", "right")]


def test_a_click_mid_walk_hops_on_the_spot_then_walks_on_the_same_way(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.left, FLOOR))
    kata.run(32 + 16)  # a quarter of a second into a walk to the right
    assert (kata.animation(), kata.facing()) == ("walk", Facing.RIGHT)
    x, where = kata.window.body.x, kata.window.pos()
    kata.click()
    kata.run(HOP_TICKS)
    assert (kata.animation(), kata.facing()) == ("walk", Facing.RIGHT)
    assert (kata.window.body.x, kata.window.pos()) == (x, where)  # it didn't move while it hopped
    kata.run(64)
    assert kata.window.body.x == x + SPEED  # and walks on at the sheet's speed


def test_facing_left_the_hop_is_drawn_mirrored(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.right, FLOOR))  # its walk heads left
    kata.run(32 + 16)
    assert kata.facing() is Facing.LEFT
    kata.click()
    kata.run(HOP_TICKS // 2)
    assert (kata.animation(), kata.facing()) == ("happy", Facing.LEFT)
    assert kata.drawn_from(Facing.LEFT)
    kata.run(HOP_TICKS - HOP_TICKS // 2)
    assert (kata.animation(), kata.facing()) == ("walk", Facing.LEFT)


def test_ten_fast_clicks_never_leave_kata_stuck_or_stacked(kata: Rig) -> None:
    for _ in range(10):
        kata.click()
        kata.run(10)  # 6.4 clicks a second
    kata.run(HOP_TICKS)
    assert kata.animation() == "idle"
    assert kata.others() == ["click"] * 10
    # The clicks at ticks 0 and 50 hop; the other eight land mid-hop and are ignored.
    assert kata.states() == [("idle", "happy", "right"), ("happy", "idle", "right")] * 2


def test_two_quick_clicks_count_as_two_though_qt_makes_the_second_a_double_click(kata: Rig) -> None:
    # Observed offscreen through the window's QWindow (2026-11-26): for two quick clicks Qt sends
    # press, release, double-click, release. Qt's default double-click handler calls the press
    # handler, so the second click still counts.
    at = kata.scruff()
    kata.press(at)
    kata.release(at)
    kata.double_click(at)
    kata.release(at)
    assert kata.others() == ["click", "click"]
    assert kata.clicks == 2


def test_a_click_while_falling_changes_nothing(kata: Rig) -> None:
    above = lift(kata, 300)
    kata.run(32)
    kata.release(above)
    kata.run(10)
    before = kata.states()
    kata.click()
    assert kata.others()[-1] == "click"
    assert kata.states() == before  # no state line: the brain ignored it
    kata.run(22)  # the 32nd tick of the fall, as with no click
    assert (kata.window.pos(), kata.animation()) == (on_floor(611), "idle")


# --- What the menu calls ----------------------------------------------------------------------


def image(frame: QPixmap) -> QImage:
    """A frame's pixels, in one format, so two frames compare by what they show."""
    return frame.toImage().convertToFormat(QImage.Format.Format_ARGB32)


def big_on_floor(x: int) -> QPoint:
    """The window's top-left corner at BIG with the feet at column x on the floor."""
    return QPoint(*window_origin((x, FLOOR), SHEET, BIG))


def test_a_rescale_grows_kata_upwards_from_its_paws(kata: Rig) -> None:
    kata.window.rescale(BIG)
    size = QSize(SHEET.frame_w * BIG, SHEET.frame_h * BIG)
    assert (kata.window.size(), kata.window.minimumSize(), kata.window.maximumSize()) == (size, size, size)
    assert (kata.window.body.x, kata.window.body.y) == START  # the feet didn't move
    assert kata.window.pos() == big_on_floor(611)
    assert kata.window.isVisible()


def test_after_a_rescale_both_facings_draw_the_frames_at_the_new_size(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.right, FLOOR))  # its walk will head left
    kata.window.rescale(BIG)
    big = load_frames(SHEET, BIG)
    assert image(kata.window.frame()) == image(big["idle"][0])
    kata.run(32 + 16)
    assert (kata.animation(), kata.facing()) == ("walk", Facing.LEFT)
    assert image(kata.window.frame()) == image(mirrored(big)["walk"][kata.window.animator.frame])


def test_rescaled_mid_walk_kata_walks_on_at_the_sheet_s_speed_for_that_size(make: Callable[..., Rig]) -> None:
    kata = make(behaviour=WALK_SOON)
    kata.run(32 + 16)  # a quarter of a second into a walk, from the middle of the floor
    assert kata.animation() == "walk"
    facing, x = kata.facing(), kata.window.body.x
    kata.window.rescale(BIG)
    assert (kata.animation(), kata.facing(), kata.window.body.x) == ("walk", facing, x)
    kata.run(64)
    assert abs(kata.window.body.x - x) == walk_speed(SHEET, BIG)  # 60 px in a second, to the last bit
    assert kata.window.pos() == big_on_floor(round(kata.window.body.x))


def test_rescaled_at_the_screen_s_right_end_kata_stays_on_the_desktop(make: Callable[..., Rig]) -> None:
    kata = make(start=(WALK_ENDS.right, FLOOR))
    kata.window.rescale(BIG)
    # At once, not on the next tick: the feet are pulled in to the right end at the new size.
    assert kata.window.body.x == feet_bounds(AREA, SHEET, BIG).right
    assert kata.window.x() + kata.window.width() == AREA.x + AREA.w
    assert kata.window.y() == big_on_floor(611).y()


def test_rescaled_mid_fall_kata_falls_on_and_lands_on_the_floor(kata: Rig) -> None:
    above = lift(kata, 300)
    kata.run(32)
    kata.release(above)
    kata.run(10)
    kata.window.rescale(BIG)
    assert kata.animation() == "fall"
    kata.run(21)
    assert kata.animation() == "fall"
    kata.run(1)  # the 32nd tick of the fall, as at the old size
    assert (kata.window.pos(), kata.animation()) == (big_on_floor(611), "idle")
    assert kata.others()[-1] == "landed"


def test_always_on_top_turns_off_and_on_with_the_window_still_shown(kata: Rig) -> None:
    # Measured on the desktop (step 6 of M5): QWidget.setWindowFlag hides the window, which Kata
    # would show as a blink. So the window must stay shown, with Qt's two records of its flags
    # agreeing: the widget's, and its native window's.
    window = kata.window
    others = window.windowFlags() & ~ON_TOP
    window.set_on_top(False)
    assert (window.windowFlags(), window.windowHandle().flags()) == (others, others)
    assert window.isVisible()
    window.set_on_top(True)
    assert (window.windowFlags(), window.windowHandle().flags()) == (others | ON_TOP, others | ON_TOP)
    assert window.isVisible()


def test_always_on_top_turned_off_before_the_first_show_holds_once_shown(app: QApplication) -> None:
    kata = Rig(shown=False)  # as app.py builds it, with the settings read first
    try:
        kata.window.set_on_top(False)
        kata.window.show()
        assert not kata.window.windowFlags() & ON_TOP
        assert not kata.window.windowHandle().flags() & ON_TOP
    finally:
        kata.window.close()


def test_sit_sleep_and_carry_on_are_obeyed_at_once_and_logged(kata: Rig) -> None:
    kata.window.sit()
    assert (kata.animation(), kata.window.ordered) == ("sit", State.SIT)
    kata.window.sleep()
    assert (kata.animation(), kata.window.ordered) == ("sleep", State.SLEEP)
    kata.window.carry_on()
    assert (kata.animation(), kata.window.ordered) == ("idle", None)
    assert kata.states() == [("idle", "sit", "right"), ("sit", "sleep", "right"), ("sleep", "idle", "right")]


def test_a_pause_stops_a_walk_at_once_and_logs_it_and_unpausing_lets_kata_walk(
    make: Callable[..., Rig],
) -> None:
    kata = make(behaviour=WALK_SOON, start=(WALK_ENDS.left, FLOOR))
    kata.run(32 + 16)
    assert kata.animation() == "walk"
    kata.window.pause(True)
    assert (kata.animation(), kata.window.brain.paused) == ("idle", True)
    assert kata.states()[-1] == ("walk", "idle", "right")
    x = kata.window.body.x
    kata.run(64 * 2)  # WALK_SOON picks only walks after an idle: paused, Kata idles on
    assert (kata.animation(), kata.window.body.x) == ("idle", x)
    kata.window.pause(False)
    assert not kata.window.brain.paused
    kata.run(64)
    assert kata.animation() == "walk"


def test_a_right_click_on_kata_pops_up_the_menu_it_was_given_at_the_pointer(kata: Rig) -> None:
    x, y = kata.scruff()
    at = QPoint(round(x), round(y))
    right_click = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, at - kata.window.pos(), at)
    QApplication.sendEvent(kata.window, right_click)  # no menu given yet: nothing happens
    menu = QMenu()
    menu.addAction("Sit")
    kata.window.menu = menu
    QApplication.sendEvent(kata.window, right_click)
    try:
        # popup(), not exec(): exec() waits until the menu closes, popup() returns at once.
        assert (menu.isVisible(), menu.pos()) == (True, at)
    finally:
        menu.close()


@pytest.mark.slow
def test_ten_minutes_of_the_app_s_own_behaviour_clicked_at_first(make: Callable[..., Rig]) -> None:
    # The smoke test: the real window, brain, body and animator, wired as app.py wires them. Kata
    # is clicked every 3 s for two minutes, then left alone for eight, long enough to nap.
    kata = make(behaviour=BehaviourConfig(), seed=7)
    longest_hop = math.ceil(HOP.frames / HOP.fps * 16)  # in ticks of 1/16 s
    columns: set[int] = set()
    hopping = 0  # ticks in a row spent hopping
    for tick in range(10 * 60 * 16):  # ticks of 1/16 s
        if tick < 2 * 60 * 16 and tick % (3 * 16) == 0:
            kata.click()
        kata.now += 1 / 16
        kata.window.tick()
        where = kata.window.pos()
        assert AREA.x <= where.x() and where.x() + kata.window.width() <= AREA.x + AREA.w
        assert AREA.y <= where.y() and where.y() + SHEET.ground_y * SCALE <= FLOOR
        columns.add(where.x())
        hopping = hopping + 1 if kata.animation() == "happy" else 0
        assert hopping <= longest_hop, f"stuck hopping, {tick / 16:.3f} s in"
    assert len(columns) > 1  # it wandered
    assert {"walk", "sit", "sleep", "happy"} <= {to for _, to, _ in kata.states()}
