"""The sprite metadata must describe the PNG that actually ships, and the frames cut from it.

Tests that only read the PNG use a QImage, which needs no QApplication. Those that cut frames
with load_frames() or make the tray icon get QPixmaps, which do need one: the `app` fixture
(conftest.py), on Qt's offscreen platform. Frames are compared row by row as bytes, all in one
pixel format (ARGB32, premultiplied), which is what QPixmap.toImage() gives here (checked).
"""

from __future__ import annotations

import importlib.util
import sys
from importlib.resources import as_file, files
from pathlib import Path
from types import ModuleType

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from kata.sheet import SheetInfo, read_sheet_info
from kata.sprites import load_frames, mirrored, tray_icon

FORMAT = QImage.Format.Format_ARGB32_Premultiplied
MAKE_SPRITES = Path(__file__).resolve().parent.parent / "tools" / "make_sprites.py"

# What the tray asks its icon for on Windows at 150% display scaling, seen in step 4 of the M5
# plan: Windows' small-icon size there (SM_CXSMICON, 24 screen pixels), taken as 24 Qt units at a
# device-pixel ratio of 1.5, so 36 pixels.
TRAY_REQUEST = QSize(24, 24)
TRAY_DPR = 1.5


def load_make_sprites() -> ModuleType:
    """Import tools/make_sprites.py by its path: the tools folder is not a package."""
    spec = importlib.util.spec_from_file_location("make_sprites", MAKE_SPRITES)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sheet_image(info: SheetInfo) -> QImage:
    with as_file(files("kata").joinpath("assets", info.image)) as path:
        return QImage(str(path))  # QImage, unlike QPixmap, works without a QApplication


def rows(image: QImage) -> list[bytes]:
    """The image's rows of pixels as bytes, four per pixel."""
    image = image.convertToFormat(FORMAT)
    data, line, width = bytes(image.constBits()), image.bytesPerLine(), image.width() * 4
    return [data[y * line : y * line + width] for y in range(image.height())]


def pixels(row: bytes) -> list[bytes]:
    return [row[i : i + 4] for i in range(0, len(row), 4)]


def test_animations_fit_inside_the_sheet() -> None:
    info = read_sheet_info()
    sheet = sheet_image(info)
    assert not sheet.isNull()
    for anim in info.animations.values():
        assert anim.frames >= 1
        assert anim.fps > 0
        assert anim.frames * info.frame_w <= sheet.width(), anim.name
        assert (anim.row + 1) * info.frame_h <= sheet.height(), anim.name


def test_feet_stand_on_the_ground_line() -> None:
    info = read_sheet_info()
    sheet = sheet_image(info)
    # In the first idle frame the paws (with their outline) reach the row just above
    # ground_y, and nothing is drawn from ground_y down.
    assert any(sheet.pixelColor(x, info.ground_y - 1).alpha() > 0 for x in range(info.frame_w))
    for y in range(info.ground_y, info.frame_h):
        assert all(sheet.pixelColor(x, y).alpha() == 0 for x in range(info.frame_w))


@pytest.mark.parametrize("scale", [1, 2, 3])
def test_every_animation_gets_its_frames_at_frame_size_times_scale(app: QApplication, scale: int) -> None:
    info = read_sheet_info()
    frames = load_frames(info, scale)
    assert set(frames) == set(info.animations)
    for name, anim in info.animations.items():
        assert len(frames[name]) == anim.frames, name
        for frame in frames[name]:
            assert (frame.width(), frame.height()) == (info.frame_w * scale, info.frame_h * scale), name


@pytest.mark.parametrize("scale", [1, 2, 3])
def test_every_sheet_pixel_becomes_a_scale_by_scale_block(app: QApplication, scale: int) -> None:
    # Nearest-neighbour scaling: each output row repeats a sheet row's pixels `scale` times each,
    # and each sheet row is used for `scale` output rows. Smooth scaling would blend neighbours.
    info = read_sheet_info()
    sheet = rows(sheet_image(info))
    frames = load_frames(info, scale)
    for name, anim in info.animations.items():
        for col, frame in enumerate(frames[name]):
            for y, row in enumerate(rows(frame.toImage())):
                source = pixels(sheet[anim.row * info.frame_h + y // scale])
                cell = source[col * info.frame_w : (col + 1) * info.frame_w]
                assert row == b"".join(px * scale for px in cell), (name, col, y)


def idle_cut(info: SheetInfo) -> QImage:
    """idle's first frame cut by the tray box, straight from the sheet."""
    x, y, w, h = info.icon
    return sheet_image(info).copy(x, info.animations["idle"].row * info.frame_h + y, w, h)


def test_the_tray_box_holds_the_whole_head_and_its_outline_in_idles_first_frame() -> None:
    # Where make_sprites.py stamps the head in a standing pose, and the ring of pixels around it,
    # where the outline goes: all of it is drawn in idle's first frame, and all of it is in the box.
    tool = load_make_sprites()
    info = read_sheet_info()
    sheet = sheet_image(info)
    top = info.animations["idle"].row * info.frame_h
    hx, hy = tool.HEAD_AT
    head = {(hx + x, hy + y) for y, row in enumerate(tool.HEAD) for x, ch in enumerate(row) if ch != "."}
    ring = {(x + dx, y + dy) for x, y in head for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - head
    bx, by, bw, bh = info.icon
    for x, y in sorted(head | ring):
        assert bx <= x < bx + bw and by <= y < by + bh, (x, y)
        assert sheet.pixelColor(x, top + y).alpha() == 255, (x, y)


def test_the_tray_icon_is_idles_first_frame_cut_by_the_box_at_one_size(app: QApplication) -> None:
    info = read_sheet_info()
    _, _, w, h = info.icon
    icon = tray_icon(info)
    assert icon.availableSizes() == [QSize(w, h)]
    assert rows(icon.pixmap(QSize(w, h)).toImage()) == rows(idle_cut(info))


def test_at_150_percent_the_tray_gets_the_image_unchanged(app: QApplication) -> None:
    # Windows' tray slot there is 24 screen pixels, but Qt asks for 36 (24 x 1.5). Qt never
    # enlarges an icon's image, and it would shrink a larger one smoothly, blurring it. So the
    # icon holds one image, exactly the slot's size, and it comes back as it is.
    info = read_sheet_info()
    _, _, w, h = info.icon
    assert (w, h) == (TRAY_REQUEST.width(), TRAY_REQUEST.height())
    got = tray_icon(info).pixmap(TRAY_REQUEST, TRAY_DPR)
    assert (got.width(), got.height()) == (w, h)
    assert rows(got.toImage()) == rows(idle_cut(info))


def test_mirrored_frames_are_the_frames_flipped_left_to_right(app: QApplication) -> None:
    frames = load_frames(read_sheet_info(), 3)
    flipped = mirrored(frames)
    assert set(flipped) == set(frames)
    for name, cut in frames.items():
        assert len(flipped[name]) == len(cut), name
        for original, mirror in zip(cut, flipped[name], strict=True):
            assert mirror.size() == original.size(), name
            expected = [b"".join(reversed(pixels(row))) for row in rows(original.toImage())]
            assert rows(mirror.toImage()) == expected, name
