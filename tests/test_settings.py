"""kata.settings saves the menu's choices as JSON and loads them back, without Qt.

Every test works in a folder of its own from pytest, never the real settings folder. The
Hypothesis tests share one folder per test (tmp_path_factory), since a function-scoped tmp_path
would be reused across examples anyway; each example overwrites the one file.

A file the tests write by hand is a whole object by default (`GOOD`, which differs from the
defaults in every field), so a test changes one thing and sees what that one thing does.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any, NoReturn

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kata.settings import SCALES, VERSION, Loaded, Settings, load, save

GOOD = {"version": 1, "scale": 4, "paused": True, "on_top": False}
READ = Settings(scale=4, paused=True, on_top=False)  # GOOD, as settings
FIELDS = ("scale", "paused", "on_top")


def write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def defaults(reason: str) -> Loaded:
    return Loaded(Settings(), (reason,))


# --- The settings themselves ---------------------------------------------------------------------


def test_the_defaults_are_size_3_wandering_and_on_top() -> None:
    assert Settings() == Settings(scale=3, paused=False, on_top=True)
    assert Settings().scale in SCALES
    assert SCALES == (2, 3, 4)  # the sizes the menu offers


def test_settings_cannot_be_changed_in_place() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        Settings().scale = 4  # type: ignore[misc]


def test_what_load_found_cannot_be_changed_in_place() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        Loaded(Settings(), ()).fallbacks = ("scale",)  # type: ignore[misc]


# --- A round trip ---------------------------------------------------------------------------------


def test_saved_settings_load_back_the_same_with_nothing_falling_back(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save(READ, path)
    assert load(path) == Loaded(READ, ())


def test_the_file_is_a_json_object_with_the_version_first(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save(Settings(scale=2), path)
    text = path.read_text(encoding="utf-8")
    assert json.loads(text) == {"version": 1, "scale": 2, "paused": False, "on_top": True}
    assert list(json.loads(text)) == ["version", "scale", "paused", "on_top"]
    assert VERSION == 1


def test_the_file_is_laid_out_for_a_person_to_edit(tmp_path: Path) -> None:
    # One key per line, indented two spaces, with a newline at the end. Read back as text, so the
    # line endings are the platform's own.
    path = tmp_path / "settings.json"
    save(READ, path)
    expected = '{\n  "version": 1,\n  "scale": 4,\n  "paused": true,\n  "on_top": false\n}\n'
    assert path.read_text(encoding="utf-8") == expected


def test_a_save_replaces_the_last_one(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save(READ, path)
    save(Settings(scale=2), path)
    assert load(path).settings == Settings(scale=2)


def test_a_save_makes_the_folder_and_leaves_only_the_file(tmp_path: Path) -> None:
    path = tmp_path / "Kata" / "deeper" / "settings.json"
    save(READ, path)
    save(READ, path)
    assert [p.name for p in path.parent.iterdir()] == ["settings.json"]
    assert load(path).settings == READ


def test_a_save_where_the_folder_cannot_be_made_raises(tmp_path: Path) -> None:
    blocker = tmp_path / "Kata"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    with pytest.raises(OSError):
        save(READ, blocker / "settings.json")


def test_a_save_onto_a_folder_raises_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.mkdir()
    with pytest.raises(OSError):
        save(READ, path)
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


def test_a_write_refused_before_the_file_exists_raises_that_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Nothing was made, so the clean-up finds nothing to remove. The caller, and the log line it
    # writes, must get the write's own error, not a "file not found" from the clean-up. Such a
    # refusal is hard to arrange for real, so writing is replaced.
    refusal = PermissionError("refused")

    def refuse(self: Path, *args: object, **kwargs: object) -> NoReturn:
        raise refusal

    monkeypatch.setattr(Path, "write_text", refuse)
    with pytest.raises(PermissionError) as raised:
        save(READ, tmp_path / "settings.json")
    assert raised.value is refusal
    assert list(tmp_path.iterdir()) == []


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("settings") / "settings.json"


@given(scale=st.sampled_from(SCALES), paused=st.booleans(), on_top=st.booleans())
def test_any_valid_settings_come_back_unchanged(shared: Path, scale: int, paused: bool, on_top: bool) -> None:
    settings = Settings(scale=scale, paused=paused, on_top=on_top)
    save(settings, shared)
    assert load(shared) == Loaded(settings, ())


# --- A file that can't be trusted: all defaults --------------------------------------------------


def test_a_missing_file_gives_the_defaults(tmp_path: Path) -> None:
    assert load(tmp_path / "settings.json") == defaults("missing")


def test_a_folder_where_the_file_should_be_gives_the_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.mkdir()
    assert load(path) == defaults("unreadable")


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"", "not-json"),
        (b"\xff\xfe\x00{", "not-utf-8"),
        (b'{"version": 1, "scale": 4', "not-json"),  # cut short
        (b"{version: 1}", "not-json"),
        (b"[" * 100_000 + b"]" * 100_000, "not-json"),  # deeper than the parser goes
        (b"1" * 5000, "not-json"),  # longer than Python turns into an int
        (b"[1, 2]", "not-an-object"),
        (b'"settings"', "not-an-object"),
        (b"null", "not-an-object"),
    ],
    ids=["empty", "not-utf-8", "cut-short", "bare-keys", "too-deep", "too-long", "list", "string", "null"],
)
def test_a_file_that_is_not_a_json_object_gives_the_defaults(
    tmp_path: Path, content: bytes, reason: str
) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(content)
    assert load(path) == defaults(reason)


@pytest.mark.parametrize("version", [2, 0, "1", True, 1.0, None], ids=repr)
def test_another_version_gives_the_defaults(tmp_path: Path, version: object) -> None:
    path = write(tmp_path / "settings.json", {**GOOD, "version": version})
    assert load(path) == defaults("other-version")


def test_no_version_gives_the_defaults(tmp_path: Path) -> None:
    path = write(tmp_path / "settings.json", {key: value for key, value in GOOD.items() if key != "version"})
    assert load(path) == defaults("other-version")


def test_a_byte_order_mark_from_a_text_editor_is_fine(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(GOOD).encode("utf-8"))
    assert load(path) == Loaded(READ, ())


# --- A readable file with a bad value: that value alone falls back ------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("scale", 7),
        ("scale", 1),
        ("scale", "3"),
        ("scale", True),  # Python counts a bool as an int; the file doesn't
        ("scale", 3.0),
        ("scale", None),
        ("paused", "yes"),
        ("paused", 1),  # 1 is not a yes
        ("paused", None),
        ("on_top", 0),
        ("on_top", "true"),
        ("on_top", [True]),
    ],
    ids=repr,
)
def test_one_bad_value_falls_back_alone_and_is_named(tmp_path: Path, field: str, value: object) -> None:
    path = write(tmp_path / "settings.json", {**GOOD, field: value})
    expected = dataclasses.replace(READ, **{field: getattr(Settings(), field)})
    assert load(path) == Loaded(expected, (field,))


def test_missing_values_fall_back_and_are_named_in_field_order(tmp_path: Path) -> None:
    path = write(tmp_path / "settings.json", {"version": 1, "paused": True})
    assert load(path) == Loaded(Settings(paused=True), ("scale", "on_top"))


def test_unknown_keys_are_ignored(tmp_path: Path) -> None:
    path = write(tmp_path / "settings.json", {**GOOD, "colour": "red", "position": [1, 2]})
    assert load(path) == Loaded(READ, ())


# --- Anything at all -----------------------------------------------------------------------------

JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=8,
)


def valid(field: str, value: object) -> bool:
    """The test's own word on a good value, written apart from the module's."""
    if field == "scale":
        return isinstance(value, int) and not isinstance(value, bool) and value in (2, 3, 4)
    return isinstance(value, bool)


@pytest.mark.slow
@given(
    data=st.fixed_dictionaries(
        {},
        optional={
            "version": st.just(1) | JSON,
            "scale": st.sampled_from(SCALES) | JSON,
            "paused": st.booleans() | JSON,
            "on_top": st.booleans() | JSON,
        },
    ),
    extra=st.dictionaries(st.text(), JSON, max_size=3),
)
def test_any_json_object_loads_into_valid_settings(
    shared: Path, data: dict[str, object], extra: dict[str, object]
) -> None:
    data = {**extra, **data}
    write(shared, data)
    loaded = load(shared)
    for field in FIELDS:
        assert valid(field, getattr(loaded.settings, field))
    version = data.get("version")
    if not (isinstance(version, int) and not isinstance(version, bool) and version == 1):
        assert loaded == defaults("other-version")
        return
    kept: dict[str, Any] = {
        field: data[field] for field in FIELDS if field in data and valid(field, data[field])
    }
    assert loaded.settings == dataclasses.replace(Settings(), **kept)
    assert loaded.fallbacks == tuple(field for field in FIELDS if field not in kept)


@pytest.mark.slow
@given(content=st.binary(max_size=200))
def test_any_bytes_at_all_load_without_raising(shared: Path, content: bytes) -> None:
    shared.write_bytes(content)
    loaded = load(shared)
    for field in FIELDS:
        assert valid(field, getattr(loaded.settings, field))
