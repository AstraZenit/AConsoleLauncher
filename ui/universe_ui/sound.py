"""The launcher's own sound levels: HOME music and interface sound effects, kept in ui-memory.json."""

from PySide6.QtCore import QObject, Signal, Slot

from .qt import Property

MUSIC_KEY = "musicVolume"
EFFECTS_KEY = "effectsVolume"
DEFAULT_MUSIC = 28
DEFAULT_EFFECTS = 100
MIN_VOLUME = 0
MAX_VOLUME = 100
STEP = 5


def clamp(value, fallback):
    """A 0–100 whole percentage, or `fallback` when the saved value is unusable."""
    try:
        number = round(float(value))
    except (TypeError, ValueError):
        return fallback
    return max(MIN_VOLUME, min(MAX_VOLUME, number))


class Sound(QObject):
    changed = Signal()

    def __init__(self, memory, parent=None):
        super().__init__(parent)
        self._memory = memory
        self._music = clamp(memory.get(MUSIC_KEY), DEFAULT_MUSIC) if memory is not None else DEFAULT_MUSIC
        self._effects = clamp(memory.get(EFFECTS_KEY), DEFAULT_EFFECTS) if memory is not None else DEFAULT_EFFECTS

    def _set(self, key, value, current):
        volume = clamp(value, current)
        if volume == current:
            return current
        if self._memory is not None:
            self._memory.set(key, volume)
        return volume

    @Slot(int)
    def setMusicVolume(self, value):
        self.musicVolume = value

    @Slot(int)
    def setEffectsVolume(self, value):
        self.effectsVolume = value

    @Slot(str, int)
    def setVolume(self, key, value):
        if key == "music_volume":
            self.musicVolume = value
        elif key == "effects_volume":
            self.effectsVolume = value

    def _music_get(self):
        return self._music

    def _music_set(self, value):
        music = self._set(MUSIC_KEY, value, self._music)
        if music != self._music:
            self._music = music
            self.changed.emit()

    def _effects_get(self):
        return self._effects

    def _effects_set(self, value):
        effects = self._set(EFFECTS_KEY, value, self._effects)
        if effects != self._effects:
            self._effects = effects
            self.changed.emit()

    musicVolume = Property(int, _music_get, _music_set, notify=changed)
    effectsVolume = Property(int, _effects_get, _effects_set, notify=changed)
