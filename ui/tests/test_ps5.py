from pathlib import Path

import pytest
from looks import Look, call, invoke, page_name, read, settle
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtTest import QTest
from uitest import descendant, descendants, record, until

from universe_ui import host

QML = Path(__file__).resolve().parents[1] / "universe_ui" / "qml"


@pytest.fixture
def ps5(api):
    shown = Look(api, "ps5")
    yield shown.window, shown.root
    shown.close()


def test_the_row_opens_on_the_last_game_with_the_welcome_hub_before_it(ps5):
    _window, root = ps5
    home = root.findChild(QObject, "homePage")
    kinds = [e["kind"] for e in read(home, "gameEntries")]
    assert kinds[0] == "welcome" and kinds[-4:] == ["store", "addstore", "gallery", "library"]
    assert home.property("index") == 1 and home.property("currentGame").property("id") == "the-technomancer"
    assert home.property("heroShown") is True and home.property("zone") == "rail"


def test_the_home_tiles_are_the_games_square_art_just_like_the_console_s(ps5):
    _window, root = ps5
    home = root.findChild(QObject, "homePage")
    game = home.property("currentGame")
    art = descendant(
        next(
            t
            for t in descendants(root, "railTile")
            if t.isVisible() and t.property("game") is not None and t.property("game").property("id") == game.property("id")
        ),
        "tileArt",
    )
    until(lambda: art.property("shown") == "square", "the rail tile shows the square asset")
    assert art.property("squareSource") == game.property("assets").property("square")


def test_the_focused_game_s_world_drifts_and_zooms_behind_the_tiles(ps5):
    _window, root = ps5
    from uitest import pump

    # Let the opening crossfade settle on its one layer: the other fades out and holds still.
    pump(700)
    motion = next(m for m in descendants(root, "backdropMotion") if m.isVisible() and (m.parentItem().property("opacity") or 0) > 0.99)
    before = motion.property("scale")
    until(lambda: abs(motion.property("scale") - before) > 1e-5, "the world drifts and zooms behind the tiles")


def test_a_game_s_description_follows_the_interface_language(ps5, api, fake):
    _window, root = ps5
    game = api.allGames.byId("the-technomancer")
    english = game.property("description")
    fake.core._data["metadata_translations"] = {
        "the-technomancer": {
            "es-419": {
                "description": "Doscientos años después de la llegada de los primeros colonos, Marte está gobernado por corporaciones.",
                "summary": "Un RPG de ciencia ficción en un Marte hostil.",
            }
        }
    }
    api.language.setCode("es-419")
    until(lambda: game.property("description").startswith("Doscientos años"), "the description is read in the interface language")
    until(lambda: game.property("summary") == "Un RPG de ciencia ficción en un Marte hostil.")
    home = root.findChild(QObject, "homePage")
    until(lambda: home.property("currentGame").property("summary") == "Un RPG de ciencia ficción en un Marte hostil.", "the home's tagline follows it")
    api.language.setCode("en")
    until(lambda: game.property("description") == english, "back to English")


def test_a_move_drops_the_hero_and_it_comes_back_once_the_row_rests(ps5):
    window, root = ps5
    home = root.findChild(QObject, "homePage")
    QTest.keyClick(window, Qt.Key.Key_Right)
    assert home.property("heroShown") is False and home.property("titleShown") is False, "the hero and the name go at once"
    moved = home.property("currentGame").property("id")
    until(lambda: home.property("heroShown") is True)
    assert home.property("sideShown") is False, "the side tile comes last"
    until(lambda: home.property("sideShown") is True)
    assert read(home, "rested")["game"].property("id") == moved


def test_a_hub_tile_after_the_games_says_what_it_is_in_the_hero_once_the_row_rests(ps5):
    window, root = ps5
    home = root.findChild(QObject, "homePage")
    hero = root.findChild(QObject, "homeHero")
    for kind in ("addstore", "library"):
        while read(home, "entry")["kind"] != kind:
            QTest.keyClick(window, Qt.Key.Key_Right)
        until(lambda: home.property("heroShown") is True and hero.property("visible") is True, f"the hero rests on {kind}")
        assert read(hero, "entry")["label"] == read(home, "entry")["label"], kind


@pytest.mark.parametrize("size", [(1280, 800), (1280, 720)])
@pytest.mark.parametrize(("stem", "scroller"), [("StatsPage", "statsRanking"), ("MediaGalleryPage", "galleryGrid"), ("LibraryPage", "grid")])
def test_the_tab_hint_pill_sits_below_the_area_a_page_scrolls_in(api, fake, stem, scroller, size):
    import layout_screens as screens
    from PySide6.QtCore import QPointF
    from test_stats import played_today

    played_today(fake, ("control", 95), ("the-technomancer", 40))
    look = Look(api, "ps5", *size)
    try:
        page = screens.arrived(look, look.open(f"pages/{stem}.qml"))
        until(lambda: page.findChild(QObject, scroller) is not None and page.findChild(QObject, "tabHint") is not None, f"{stem} shows {scroller}")
        area, pill = page.findChild(QObject, scroller), page.findChild(QObject, "tabHint")
        reach = area.mapToScene(QPointF(0, area.height())).y()
        assert reach <= pill.mapToScene(QPointF(0, 0)).y(), "the area ends above the pill, so no row or ring runs under it"
    finally:
        look.close()


def test_down_goes_into_the_hero_then_the_hub_which_hides_the_strips_above_and_b_goes_back_up(ps5):
    window, root = ps5
    home = root.findChild(QObject, "homePage")
    scrim = root.findChild(QObject, "hubScrim")
    QTest.keyClick(window, Qt.Key.Key_Down)
    until(lambda: home.property("zone") == "hero" and home.property("scroll") > 0)
    assert scrim.property("visible") is False
    opened = {c["open"]["page"] for s in read(home, "strips") for c in s["cards"] if "open" in c}
    assert {"pages/PlayLogPage.qml", "pages/MediaGalleryPage.qml", "pages/SoftwareInfoPage.qml"} <= opened
    QTest.keyClick(window, Qt.Key.Key_Down)
    until(lambda: home.property("zone") == "hub" and home.property("strip") == 0)
    QTest.keyClick(window, Qt.Key.Key_Down)
    until(lambda: home.property("strip") == 1)
    hub = root.findChild(QObject, "hub")
    strips = [s for s in hub.childItems() if s.objectName() == "hubStrip"]
    until(lambda: strips[0].property("opacity") == 0 and scrim.property("opacity") == 1)
    assert strips[1].property("opacity") == 1 and strips[2].property("opacity") == 1
    assert strips[0].property("enabled") is False, "and a tap where it hides picks nothing"
    [facts] = [c["body"] for s in read(home, "strips") for c in s["cards"] if c.get("badge") == "info"]
    assert "GOG" in facts and [i.property("truncated") for i in descendants(hub, "") if i.property("text") == facts] == [False]
    QTest.keyClick(window, Qt.Key.Key_Escape)
    until(lambda: home.property("zone") == "rail" and home.property("scroll") == 0)


def test_the_hero_never_shows_the_plain_title_while_a_logo_loads(ps5):
    window, root = ps5
    home = root.findChild(QObject, "homePage")
    title = root.findChild(QObject, "heroTitle")
    logo = root.findChild(QObject, "heroLogo")
    shown = record(title.visibleChanged)
    for _ in range(2):
        QTest.keyClick(window, Qt.Key.Key_Right)
        until(lambda: home.property("heroShown") is True and logo.property("progress") == 1)
    assert title.property("visible") is False and not shown


def test_the_hero_side_tile_takes_a_screenshot_before_the_banner(ps5):
    _window, root = ps5
    game = root.findChild(QObject, "homePage").property("currentGame")
    side = root.findChild(QObject, "homeHero").property("sideArt").toString()
    shots = [s.toString() if isinstance(s, QUrl) else QUrl.fromLocalFile(s).toString() for s in game.property("assets").property("screenshotList")]
    assert side in shots, "the fixture's games have a banner too"


def test_the_hub_s_info_card_leads_with_the_publisher_never_the_game_s_title(ps5, api, fake):
    _window, root = ps5
    home = root.findChild(QObject, "homePage")
    fake.core._game("control")["metadata"]["publishers"] = []
    api.allGames.byId("control").update(fake.game("control"))
    games = [api.allGames.get(i) for i in range(api.allGames.count)]
    assert any(g.publisherList for g in games) and not api.allGames.byId("control").publisherList
    for game in games:
        [info] = [c for s in call(home, "hubFor", game) for c in s["cards"] if c.get("badge") == "info"]
        assert info["title"] == game.publisherList[0] if game.publisherList else info["title"] != game.title, game.id


@pytest.fixture
def frameless(monkeypatch, tmp_path):
    import shutil

    which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "ffmpeg" else which(name, *a, **k))
    monkeypatch.setenv("UNIVERSE_CACHE_HOME", str(tmp_path / "cache"))


def test_left_of_the_first_game_is_the_welcome_hub_whose_latest_recording_shows_its_game_s_art(frameless, ps5, api):
    window, root = ps5
    home = root.findChild(QObject, "homePage")
    hub = root.findChild(QObject, "welcomeHub")
    QTest.keyClick(window, Qt.Key.Key_Left)
    until(lambda: read(home, "rested")["kind"] == "welcome" and hub.property("shown") is True and read(hub, "latest"))
    latest = read(hub, "latest")
    assert latest["kind"] == "recording" and api.screens.media.image(latest["session"]) == "", "no frame extracted yet"
    assert hub.property("latestImage") != ""
    until(lambda: any(scene.property("running") for scene in descendants(window.contentItem(), "welcomeScene")), "the welcome hub's shapes drift")
    QTest.keyClick(window, Qt.Key.Key_Down)
    until(lambda: home.property("zone") == "welcome")
    QTest.keyClick(window, Qt.Key.Key_Escape)
    until(lambda: home.property("zone") == "rail")


def test_glyphs_are_the_dualsense_s_until_a_pad_is_seen_then_that_pad_s(ps5, api):
    from universe_ui.screens.controller import FakeWatcher

    _window, root = ps5
    invoke(root, "push", "pages/InstallPage.qml", {})

    # The page's hint box rebuilds its glyphs as it loads: the families are read in one pass.
    def families():
        page = root.property("topPage")
        return {g.property("family") for g in page.findChildren(QObject, "hintGlyph")} if page else set()

    assert until(families) == {"dualsense"}
    screen = api.screens.controller
    screen.restart_ms = 0
    screen.start(FakeWatcher("xbox"))
    until(lambda: families() == {"xbox"})


def evaluate(imports, expression):
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    engine = QQmlEngine()
    component = QQmlComponent(engine)
    lines = "".join(f'import "{(QML / path).as_uri()}" as {name}\n' for name, path in imports.items())
    component.setData(f"import QtQuick\n{lines}QtObject {{ property var out: {expression} }}\n".encode(), QUrl("file:///evaluate.qml"))
    obj = component.create()
    assert obj is not None, [e.toString() for e in component.errors()]
    return obj.property("out").toVariant()


def test_copy_names_the_button_the_pad_carries(app):
    names = evaluate({"Names": "ui/PadNames.js"}, "['dualsense', 'xbox', 'switch-pro'].map(f => [Names.buttonName('A', f), Names.buttonName('X', f)])")
    assert names == [["✕", "□"], ["A", "X"], ["A", "X"]]


def test_a_trophy_s_unlock_date_is_relative_and_falls_back_to_the_store_s(app):
    days_ago = "new Date(Date.now() - 3 * 86400000)"
    earned, played, unknown, rarity, unreadable, placeholder = evaluate(
        {"Trophy": "ps5/ui/Trophy.js", "Format": "core/Format.js"},
        f"[Trophy.earned({days_ago}.toISOString()), Format.lastPlayed({days_ago}), Trophy.earned(''), Trophy.rarity(-1), "
        "Trophy.earned('1727432880', 'shown'), Trophy.earned('1970-01-01T00:00:00Z', 'shown')]",
    )
    assert earned == played and unknown == "" and rarity == ""
    assert unreadable == "shown" and placeholder == "shown", "a time JS cannot read, or a placeholder, shows the store's own date"


def sound_probe(engine):
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    sound = QML / "ps5" / "sound"
    component = QQmlComponent(engine, engine)
    body = "function heard() { var o = {}; for (var k in Sound.lastPlayed) o[k] = Sound.lastPlayed[k]; return o; }"
    component.setData(f'import QtQuick\nimport "{sound.as_uri()}"\nQtObject {{ {body} }}\n'.encode(), QUrl("file:///ps5-sound-probe.qml"))
    probe = component.create()
    assert probe is not None, [e.toString() for e in component.errors()]
    engine.setObjectOwnership(probe, QQmlEngine.ObjectOwnership.CppOwnership)
    return probe


def heard(probe):
    return call(probe, "heard")


def cue(probe, action, *names):
    QTest.qWait(20)
    before = heard(probe)
    action()
    for name in names:
        until(lambda name=name, before=before: heard(probe).get(name, 0) > before.get(name, 0), f"{name} plays")


@pytest.mark.parametrize("look", ["ps5"], indirect=True)
def test_the_ps5_home_keys_play_their_sound_cues(look):
    probe = sound_probe(look.engine)
    home = look.root.findChild(QObject, "homePage")
    game = home.property("currentGame")
    favourite = "switch-off" if game.property("favorite") else "switch-on"

    cue(probe, lambda: look.press(Qt.Key.Key_F), favourite, "informative-toast")
    cue(probe, lambda: look.press(Qt.Key.Key_F), "switch-on" if favourite == "switch-off" else "switch-off")
    cue(probe, lambda: look.press(Qt.Key.Key_E), "change-space")
    until(lambda: home.property("tab") == 1, "the top bar switched to Media")
    cue(probe, lambda: look.press(Qt.Key.Key_Q), "change-space")
    until(lambda: home.property("tab") == 0, "and back to Games")

    cue(probe, lambda: look.press(Qt.Key.Key_F1), "open-option-menu")
    menu = look.menu()
    until(lambda: menu.property("open") is True, "Start opens the game menu")
    cue(probe, lambda: look.press(Qt.Key.Key_Escape), "close-option-menu")
    until(lambda: menu.property("open") is False, "B closes it")

    for grade, name in (("gold", "trophy"), ("platinum", "platinum-trophy")):
        before = heard(probe)
        look.api.home.achievementUnlocked.emit({"name": "Trophy", "description": "", "icon": "", "rarityText": "", "grade": grade})
        until(lambda name=name, before=before: heard(probe).get(name, 0) > before.get(name, 0), f"{grade} unlocks play {name}")


def test_the_ps5_control_center_keys_play_their_sound_cues(api, fake):
    def press(overlay, key, times=1):
        for _ in range(times):
            QTest.qWait(20)
            QTest.keyClick(overlay, key)

    look = Look(api, "ps5")
    overlay = host.create_overlay(look.engine, look.window.size())
    api.home.attachOverlay(overlay)
    overlay.show()
    settle(overlay)
    try:
        probe = sound_probe(look.engine)
        fake.launch("mirrors-edge", "")
        until(lambda: api.home.shown == "game")
        before = heard(probe)
        api.home.openDock()
        overlay.requestActivate()
        dock = until(lambda: overlay.findChild(QObject, "controlCenter"))
        until(lambda: dock.property("activeFocus"), "the Control Center takes the focus")
        until(lambda: heard(probe).get("open-control-center", 0) > before.get("open-control-center", 0))

        at = [i["id"] for i in read(dock, "icons")].index("sound")
        press(overlay, Qt.Key.Key_Down)
        until(lambda: dock.property("zone") == "bar")
        for _ in range(at):
            press(overlay, Qt.Key.Key_Right)
        until(lambda: dock.property("icon") == at)
        if at > 0:
            assert heard(probe).get("tick", 0) > 0, "moving the bar ticks"
        cue(probe, lambda: press(overlay, Qt.Key.Key_Return), "change-panel")
        until(lambda: dock.property("zone") == "panel" and read(dock, "target")["id"] == "vol")
        cue(probe, lambda: press(overlay, Qt.Key.Key_Right), "slider")
        cue(probe, lambda: press(overlay, Qt.Key.Key_Escape), "change-panel2")
        until(lambda: dock.property("zone") == "bar")
        cue(probe, lambda: press(overlay, Qt.Key.Key_Escape), "close-control-center")
        until(lambda: api.home.open is False)

        before = heard(probe)
        api.home.openDock()
        overlay.requestActivate()
        until(lambda: dock.property("activeFocus") and dock.property("open") is True)
        cue(probe, lambda: press(overlay, Qt.Key.Key_I), "screenshot")
    finally:
        if api.home.shown == "game":
            api.home.stop()
            until(lambda: api.universe.currentSession is None)
        overlay.close()
        look.close()


def test_every_tab_bar_boxes_its_focused_tab_the_same_way(ps5):
    window, root = ps5
    for source in ["", "pages/LibraryPage.qml", "pages/InstallPage.qml", "pages/MediaGalleryPage.qml"]:
        page = root.findChild(QObject, "homePage")
        if source:
            invoke(root, "push", source, {})
            name = page_name(source)
            page = until(lambda name=name: (top := root.property("topPage")) is not None and top.objectName() == name and top.property("activeFocus") and top)
        for _ in range(3):
            QTest.keyClick(window, Qt.Key.Key_Up)
        bar = until(lambda page=page: page.findChild(QObject, "tabBar"), source)
        tabs = [t for t in bar.childItems() if t.objectName() == "tabLabel"]
        until(lambda tabs=tabs: any(t.property("focused") for t in tabs), source)
        assert len(tabs) >= 2 and sum(t.property("focused") for t in tabs) == 1, source
