from looks import Look, activate, content_rows
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QWindow
from uitest import until

from universe_ui.api import Memory
from universe_ui.display import Display, resolution_choices


def choose(look, page, key, label):
    """Opens a Graphics row's enum picker and picks `label` by keys."""
    rows = content_rows(page)
    row = next(r for r in rows if r.get("key") == key)
    choices = row["choices"]
    at, want = choices.index(row["value"]), choices.index(label)
    activate(page, rows, key=key)
    menu = look.value_menu(page)
    until(lambda: menu.property("open") is True, "the choices open")
    if at != want:
        look.press(Qt.Key.Key_Down if want > at else Qt.Key.Key_Up, abs(want - at))
    look.press(Qt.Key.Key_Return)
    until(lambda: next(r for r in content_rows(page) if r.get("key") == key)["value"] == label, "the row shows the pick")


def test_graphics_section_changes_mode_and_resolution_in_every_look(look, api):
    page = look.settings("graphics")
    until(lambda: content_rows(page))
    rows = {r["key"]: r for r in content_rows(page) if r.get("key") in ("window_mode", "resolution")}
    assert set(rows) == {"window_mode", "resolution"}
    assert rows["window_mode"]["value"] == "Windowed"
    assert rows["window_mode"]["choices"] == ["Windowed", "Exclusive fullscreen", "Borderless fullscreen"]

    choose(look, page, "window_mode", "Borderless fullscreen")
    until(lambda: api.display.mode == "borderless", "the mode changes")
    assert bool(look.window.flags() & Qt.WindowType.FramelessWindowHint)
    screen = look.window.screen() or QGuiApplication.primaryScreen()
    if screen is not None:
        until(lambda: (look.window.width(), look.window.height()) == (screen.geometry().width(), screen.geometry().height()), "the window fills the screen")

    choose(look, page, "resolution", api.display.resolutionLabels[-1])
    assert api.display.resolution == api.display.resolutions[-1], "the resolution is saved"


def test_window_modes_shape_the_window_and_stay_across_looks(api, fake, tmp_path):
    look = Look(api, "reprise")
    try:
        api.display.mode = "windowed"
        api.display.resolution = "1280x720"
        until(lambda: (look.window.width(), look.window.height()) == (1280, 720), "a window takes the resolution")
        assert look.window.visibility() == QWindow.Visibility.Windowed
        assert not (look.window.flags() & Qt.WindowType.FramelessWindowHint)

        api.display.mode = "borderless"
        assert look.window.visibility() == QWindow.Visibility.FullScreen
        assert look.window.flags() & Qt.WindowType.FramelessWindowHint
        screen = look.window.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            until(lambda: look.window.geometry() == screen.geometry(), "borderless fills the screen")
            bounds = look.window.geometry()
            api.display.mode = "exclusive"
            until(lambda: look.window.visibility() == QWindow.Visibility.FullScreen, "exclusive takes the screen")
            until(lambda: look.window.geometry() == bounds, "borderless and exclusive share the same bounds")
            assert not (look.window.flags() & Qt.WindowType.FramelessWindowHint)

        look.switch("switch2")
        assert api.display.mode == "exclusive" and api.display.resolution == "1280x720", "shared by every look"
    finally:
        look.close()

    memory = Memory(str(tmp_path / "memory.json"))
    assert memory.get("windowMode") == "exclusive" and memory.get("resolution") == "1280x720"
    again = Display(memory, lambda: {"width": 2560, "height": 1440}, default_mode="windowed")
    assert (again.mode, again.resolution) == ("exclusive", "1280x720")


def test_picking_the_current_mode_or_resolution_snaps_the_window_back(api, fake):
    look = Look(api, "reprise")
    try:
        api.display.mode = "windowed"
        api.display.resolution = "1600x900"
        until(lambda: (look.window.width(), look.window.height()) == (1600, 900), "the window takes the saved resolution")
        look.window.setGeometry(40, 40, 900, 600)
        api.display.resolution = "1600x900"
        until(lambda: (look.window.width(), look.window.height()) == (1600, 900), "picking the same resolution puts the window back")
        look.window.setGeometry(40, 40, 900, 600)
        api.display.mode = "windowed"
        until(lambda: (look.window.width(), look.window.height()) == (1600, 900), "picking the current mode puts the window back")
    finally:
        look.close()


def test_display_defaults_follow_fullscreen_and_reject_unknown_values(app, tmp_path):
    path = str(tmp_path / "memory.json")
    windowed = Display(Memory(path), lambda: {"width": 2560, "height": 1440}, default_mode="windowed")
    assert (windowed.mode, windowed.resolution) == ("windowed", "1920x1080")
    assert windowed.modeLabels == ["Windowed", "Exclusive fullscreen", "Borderless fullscreen"]
    assert windowed.resolutions[:4] == ["2560x1440", "1920x1080", "1600x900", "1280x720"]
    assert resolution_choices({"width": 1280, "height": 800}) == ["1280x800", "1280x720"]
    fullscreen = Display(Memory(path), dict, default_mode="exclusive")
    assert fullscreen.mode == "exclusive"
    windowed.mode = "sepia"
    windowed.resolution = "1080p"
    assert (windowed.mode, windowed.resolution) == ("windowed", "1920x1080")
    fullscreen.mode = "borderless"
    fullscreen.resolution = "1280x720"
    again = Display(Memory(path), dict, default_mode="windowed")
    assert (again.mode, again.resolution) == ("borderless", "1280x720")


def test_graphics_settings_are_found_by_search(api):
    search = api.screens.search
    search.sections = [{"id": "graphics", "label": "Graphics"}]
    search.load()
    until(lambda: search.ready)
    search.query = "borderless"
    assert any(r["target"] == {"page": "section", "id": "graphics", "key": "window_mode", "module": ""} for r in search.results)
    search.query = "window mode"
    assert search.results[0]["target"] == {"page": "section", "id": "graphics", "key": "window_mode", "module": ""}
    search.query = "resolution"
    assert any(r["target"]["id"] == "graphics" and r["target"]["key"] == "resolution" for r in search.results)
