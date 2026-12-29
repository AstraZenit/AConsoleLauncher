from looks import Look, content_rows, read
from PySide6.QtCore import QObject, QPointF, Qt, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from uitest import descendants, pump, until

from universe_ui import gamepad, host
from universe_ui.api import Memory
from universe_ui.sound import DEFAULT_EFFECTS, DEFAULT_MUSIC, Sound


def test_sound_volumes_default_and_persist(app, tmp_path):
    memory = Memory(str(tmp_path / "memory.json"))
    sound = Sound(memory)
    assert (sound.musicVolume, sound.effectsVolume) == (DEFAULT_MUSIC, DEFAULT_EFFECTS)

    changed = []
    sound.changed.connect(lambda: changed.append((sound.musicVolume, sound.effectsVolume)))
    sound.setVolume("music_volume", 60)
    sound.setVolume("effects_volume", 120)
    sound.setVolume("effects_volume", -5)
    sound.setVolume("unknown", 50)
    sound.setVolume("music_volume", 60)
    assert (sound.musicVolume, sound.effectsVolume) == (60, 0)
    assert changed == [(60, 100), (60, 0)]
    assert (memory.get("musicVolume"), memory.get("effectsVolume")) == (60, 0)

    again = Sound(Memory(str(tmp_path / "memory.json")))
    assert (again.musicVolume, again.effectsVolume) == (60, 0)


def test_sound_section_sliders_drag_and_adjust_each_look(look, api, fake):
    page = look.settings("sound")
    until(
        lambda: {"music_volume", "effects_volume"} <= {r.get("key") for r in content_rows(page) if r.get("type") == "slider"},
        "the Sound section offers the two volume sliders",
    )

    def slider(key):
        return next((i for i in descendants(page, "volumeSlider") if i.property("soundKey") == key and i.isVisible()), None)

    def drag(item, fraction):
        bar = float(item.property("barWidth") or item.width())
        height = float(item.height())
        start = item.mapToScene(QPointF(bar * 0.2, height / 2))
        end = item.mapToScene(QPointF(bar * fraction, height / 2))
        gamepad.touch(look.window, [(start.x(), start.y()), (end.x(), end.y())])

    until(lambda: any(r.get("output") for r in content_rows(page)), "the sound outputs load")
    pump(100)
    music = until(lambda: slider("music_volume"), "the music slider is drawn")
    drag(music, 0.6)
    until(lambda: 50 <= api.sound.musicVolume <= 70, "dragging the music bar changes the music volume")

    effects = until(lambda: slider("effects_volume"), "the effects slider is drawn")
    drag(effects, 0.4)
    until(lambda: 30 <= api.sound.effectsVolume <= 50, "dragging the effects bar changes the effects volume")

    api.sound.musicVolume = 50
    until(lambda: api.sound.musicVolume == 50, "the volume was set")
    holder = page.findChild(QObject, "settingsCards") or page.findChild(QObject, "settingsRows")
    model = read(holder, "rows") if holder.objectName() == "settingsCards" else read(holder, "model")
    at = next(i for i, r in enumerate(model) if r.get("key") == "music_volume")
    holder.setProperty("index", at)
    holder.setProperty("focus", True)
    look.press(Qt.Key.Key_Right)
    until(lambda: api.sound.musicVolume > 50, "Right raises the focused volume row")


def test_home_music_follows_the_music_volume_setting(app, api, fake):
    look = Look(api, "ps5", 1280, 800)
    try:
        music = until(lambda: look.root.findChild(QObject, "homeMusic"), "the home music is built")
        sound = music.property("sound")
        until(lambda: abs(sound.property("volume") - DEFAULT_MUSIC / 100) < 1e-6, "the music starts at its default level")
        api.sound.musicVolume = 55
        until(lambda: abs(sound.property("volume") - 0.55) < 1e-6, "the music follows its slider live")
    finally:
        look.close()


def test_sound_pool_voices_follow_the_effects_volume(app):
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("api", QObject())
    component = QQmlComponent(engine)
    qml = f'import QtQuick\nimport "{(host.QML_DIR / "sound").as_uri()}"\nSoundPool {{ dir: Sound.dir; poolSizes: ({{tick: 1}}); volume: 0.4 }}\n'
    component.setData(qml.encode(), QUrl("file:///pool.qml"))
    pool = component.create()
    assert pool is not None, [e.toString() for e in component.errors()]
    pool.preload()
    effect = read(pool, "voices")["tick"][0]["fx"]
    until(lambda: abs(effect.property("volume") - 0.4) < 1e-6, "the voice starts at the effects level")
    pool.setProperty("volume", 0.75)
    until(lambda: abs(effect.property("volume") - 0.75) < 1e-6, "the voices follow the effects level live")
