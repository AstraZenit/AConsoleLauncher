"""The launcher window's graphics settings: window mode and windowed resolution.

Kept in ui-memory.json, shared by every look. `windowMode` is `windowed`,
`exclusive` or `borderless`; `resolution` is `WIDTHxHEIGHT`. The host reads
the saved mode before it decides whether to start gamescope, and the Display
object applies changes to the live window as they are picked in Settings.
"""

import contextlib
import json
import os
import re

import shiboken6
from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QWindow

from .qt import Property
from .screens.paths import universe_home

MODE_KEY = "windowMode"
RESOLUTION_KEY = "resolution"
MODES = (
    ("windowed", "Windowed"),
    ("exclusive", "Exclusive fullscreen"),
    ("borderless", "Borderless fullscreen"),
)
MODE_IDS = [mode for mode, _ in MODES]
MODE_LABELS = [label for _, label in MODES]
DEFAULT_MODE = "exclusive"
DEFAULT_WINDOWED_MODE = "windowed"
DEFAULT_RESOLUTION = "1920x1080"
# After a mode change the compositor can land its configure for the old surface late: correct it for this long.
SETTLE_MS = 350
# Common 16:9 window sizes, used when they fit the screen. The current screen's own size always comes first.
STANDARD_RESOLUTIONS = ((3840, 2160), (2560, 1440), (1920, 1080), (1600, 900), (1280, 720))
RESOLUTION_RE = re.compile(r"^(\d+)\s*[xX×]\s*(\d+)$")


def memory_file(path=None):
    return path or os.path.join(universe_home("STATE", ".local/state"), "ui-memory.json")


def _read_memory(path=None):
    try:
        with open(memory_file(path)) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def saved_mode(path=None):
    """The window mode a start should use: the saved one, else the old fullscreen default."""
    mode = _read_memory(path).get(MODE_KEY)
    return mode if mode in MODE_IDS else DEFAULT_MODE


def saved_resolution(path=None):
    value = normalize_resolution(_read_memory(path).get(RESOLUTION_KEY))
    return value or DEFAULT_RESOLUTION


def normalize_resolution(value):
    match = RESOLUTION_RE.match(str(value or "").strip())
    if not match:
        return ""
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        return ""
    return f"{width}x{height}"


def parse_resolution(value):
    normal = normalize_resolution(value)
    if not normal:
        return 0, 0
    width, height = normal.split("x")
    return int(width), int(height)


def resolution_label(value):
    width, height = parse_resolution(value)
    return f"{width} × {height}" if width and height else str(value)


def resolution_choices(screen):
    """The screen's own size, then the common 16:9 sizes that fit it."""
    width = int((screen or {}).get("width") or 0)
    height = int((screen or {}).get("height") or 0)
    out = []
    if width > 0 and height > 0:
        out.append(f"{width}x{height}")
    for w, h in STANDARD_RESOLUTIONS:
        if width > 0 and height > 0 and (w > width or h > height):
            continue
        value = f"{w}x{h}"
        if value not in out:
            out.append(value)
    return out


class Display(QObject):
    changed = Signal()

    def __init__(self, memory, screen_mode=None, default_mode=DEFAULT_WINDOWED_MODE, override_mode="", parent=None):
        super().__init__(parent)
        self._memory = memory
        self._screen_mode = screen_mode or dict
        stored = memory.get(MODE_KEY)
        if override_mode in MODE_IDS:
            self._mode = override_mode
        elif stored in MODE_IDS:
            self._mode = stored
        else:
            self._mode = default_mode if default_mode in MODE_IDS else DEFAULT_WINDOWED_MODE
        self._resolution = normalize_resolution(memory.get(RESOLUTION_KEY)) or DEFAULT_RESOLUTION
        self._window = None
        self._placing = False
        self._settling = False
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._settled)

    def _live_window(self):
        window = self._window
        if window is None or not shiboken6.isValid(window):
            self._window = None
            return None
        return window

    def _screen(self):
        window = self._live_window()
        return (window.screen() if window is not None else None) or QGuiApplication.primaryScreen()

    def _place_windowed(self):
        window = self._live_window()
        if window is None or self._mode != "windowed":
            return
        width, height = parse_resolution(self._resolution)
        screen = self._screen()
        area = screen.availableGeometry() if screen is not None else QRect(0, 0, width, height)
        self._placing = True
        try:
            window.setGeometry(area.x() + max(0, (area.width() - width) // 2), area.y() + max(0, (area.height() - height) // 2), width, height)
        finally:
            self._placing = False

    def _place_borderless(self):
        window = self._live_window()
        if window is None or self._mode != "borderless":
            return
        screen = self._screen()
        if screen is not None:
            self._placing = True
            try:
                window.setGeometry(screen.geometry())
            finally:
                self._placing = False

    def _start_settling(self):
        self._settling = True
        self._settle_timer.start(SETTLE_MS)

    def _settled(self):
        self._settling = False

    def _window_resized(self, *_):
        # A compositor configure for the old surface (or an old frame) can land after a mode change: put the
        # window back where the new mode says, until it stays there.
        if not self._settling or self._placing:
            return
        window = self._live_window()
        if window is None:
            return
        if self._mode == "windowed":
            width, height = parse_resolution(self._resolution)
            if (window.width(), window.height()) != (width, height):
                self._place_windowed()
                self._settle_timer.start(SETTLE_MS)
        elif self._mode == "borderless":
            screen = self._screen()
            if screen is not None and window.geometry() != screen.geometry():
                self._place_borderless()
                self._settle_timer.start(SETTLE_MS)

    def _apply(self, settle=False):
        window = self._live_window()
        if window is None:
            return
        if self._mode == "windowed":
            window.setFlag(Qt.WindowType.FramelessWindowHint, False)
            if window.visibility() != QWindow.Visibility.Windowed:
                window.setVisibility(QWindow.Visibility.Windowed)
            self._place_windowed()
        elif self._mode == "borderless":
            # Same full-screen state and placement as Exclusive fullscreen, without a frame (and without
            # gamescope at start): the compositor puts both on the screen's exact bounds.
            window.setFlag(Qt.WindowType.FramelessWindowHint, True)
            if window.visibility() != QWindow.Visibility.FullScreen:
                window.setVisibility(QWindow.Visibility.FullScreen)
            self._place_borderless()
        else:
            window.setFlag(Qt.WindowType.FramelessWindowHint, False)
            if window.visibility() != QWindow.Visibility.FullScreen:
                window.setVisibility(QWindow.Visibility.FullScreen)
            # The selected resolution stays saved for when the window goes back to Windowed.
        if settle and self._mode in ("windowed", "borderless"):
            self._start_settling()

    def attach_window(self, window):
        self._window = window
        with contextlib.suppress(AttributeError, TypeError):
            window.screenChanged.connect(self._screen_changed)
            window.widthChanged.connect(self._window_resized)
            window.heightChanged.connect(self._window_resized)
        self._apply()

    def _screen_changed(self, *_):
        self.changed.emit()
        if self._mode != "windowed":
            self._apply()

    def _get_mode(self):
        return self._mode

    def _set_mode(self, mode):
        if mode not in MODE_IDS:
            return
        changed = mode != self._mode
        self._mode = mode
        if changed:
            self._memory.set(MODE_KEY, mode)
            self.changed.emit()
        # Picking the current mode again still snaps the window back to its saved size and frame.
        self._apply(settle=changed)

    def _get_resolution(self):
        return self._resolution

    def _set_resolution(self, value):
        normal = normalize_resolution(value)
        if not normal:
            return
        if normal != self._resolution:
            self._resolution = normal
            self._memory.set(RESOLUTION_KEY, normal)
            self.changed.emit()
        if self._mode == "windowed":
            self._apply()

    def _get_resolutions(self):
        screen = {}
        try:
            screen = self._screen_mode() or {}
        except (AttributeError, KeyError, RuntimeError, TypeError):
            screen = {}
        choices = resolution_choices(screen)
        if self._resolution not in choices:
            choices.append(self._resolution)
        return choices

    def _get_resolution_labels(self):
        return [resolution_label(value) for value in self._get_resolutions()]

    def _get_resolution_label(self):
        return resolution_label(self._resolution)

    def _get_mode_label(self):
        return dict(MODES).get(self._mode, MODE_LABELS[0])

    @Slot(str)
    def setMode(self, mode):
        self._set_mode(mode)

    @Slot(str)
    def setResolution(self, value):
        self._set_resolution(value)

    # `mode` and `resolution` take the saved ids/values; the Labels properties are what Settings shows.
    mode = Property(str, _get_mode, _set_mode, notify=changed)
    modeIds = Property(list, lambda self: list(MODE_IDS), constant=True)
    modeLabels = Property(list, lambda self: list(MODE_LABELS), constant=True)
    modeLabel = Property(str, _get_mode_label, notify=changed)
    resolution = Property(str, _get_resolution, _set_resolution, notify=changed)
    resolutions = Property(list, _get_resolutions, notify=changed)
    resolutionLabels = Property(list, _get_resolution_labels, notify=changed)
    resolutionLabel = Property(str, _get_resolution_label, notify=changed)
