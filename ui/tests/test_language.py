import json

from looks import Look, activate, content_rows, items
from PySide6.QtCore import Qt
from uitest import until

from universe_ui import language as language_module
from universe_ui.api import Memory
from universe_ui.language import Language, label_for, normalize_language, translate

CHOICE = "Español (Latinoamérica)"


def choose(look, page, key, label):
    """Opens a Language row's enum picker and picks `label` by keys."""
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


def shown_texts(item):
    return [str(c.property("text")) for c in items(item) if c.inherits("QQuickText") and c.isVisible() and c.property("text")]


def test_language_section_changes_language_in_every_look(look, api):
    page = look.settings("language")
    until(lambda: content_rows(page))
    row = next(r for r in content_rows(page) if r.get("key") == "language")
    assert row["value"] == "English"
    assert row["choices"] == ["English", CHOICE]
    until(lambda: "Language" in shown_texts(page), "the row label is drawn")

    choose(look, page, "language", CHOICE)
    until(lambda: api.language.code == "es-419", "the language changes")
    until(lambda: "Idioma" in shown_texts(page), "the page translates live")
    until(lambda: "El idioma de la interfaz." in shown_texts(page), "the section detail translates too")
    assert "Language" not in shown_texts(page), "the old label is gone"

    # and back to English through the picker
    rows = content_rows(page)
    row = next(r for r in rows if r.get("key") == "language")
    assert row["value"] == CHOICE
    choose(look, page, "language", "English")
    until(lambda: api.language.code == "en", "the language goes back")
    until(lambda: "Language" in shown_texts(page), "the page returns to English")


def test_language_persists_across_looks_and_memory(api, tmp_path):
    look = Look(api, "reprise")
    try:
        page = look.settings("language")
        until(lambda: content_rows(page))
        choose(look, page, "language", CHOICE)
        assert api.language.code == "es-419"
        look.switch("switch2")
        assert api.language.code == "es-419"
        page = look.settings("language")
        until(lambda: content_rows(page))
        assert next(r for r in content_rows(page) if r.get("key") == "language")["value"] == CHOICE
        until(lambda: "Idioma" in shown_texts(page), "the second look translates too")
    finally:
        look.close()

    memory = Memory(str(tmp_path / "memory.json"))
    assert memory.get("language") == "es-419"
    again = Language(memory)
    assert again.code == "es-419" and again.label == CHOICE


def test_language_defaults_and_falls_back(app, tmp_path):
    memory = Memory(str(tmp_path / "memory.json"))
    language = Language(memory)
    assert (language.code, language.label) == ("en", "English")
    assert language.tr("Settings", 0) == "Settings"
    language.set("es")
    assert language.code == "es-419"
    assert language.tr("Settings", language.revision) == "Configuración"
    assert language.tr("a string no dictionary holds", language.revision) == "a string no dictionary holds"
    assert language.tr("Settings", language.revision) == translate("Settings", "es-419")
    language.set("klingon")
    assert language.code == "en", "an unknown code falls back to English"
    assert normalize_language("ES-419") == "es-419" and normalize_language("Spanish") == "en"
    assert normalize_language("es-MX") == "es-419"
    assert label_for("es-419") == CHOICE


def test_language_settings_are_found_by_search(api):
    search = api.screens.search
    search.sections = [{"id": "language", "label": "Language"}]
    search.load()
    until(lambda: search.ready)
    for query in ("language", "idioma", "español"):
        search.query = query
        assert any(r["target"] == {"page": "section", "id": "language", "key": "language", "module": ""} for r in search.results)


def test_dynamic_and_composed_strings_translate():
    cases = {
        "Version 1.2.3": "Versión 1.2.3",
        "2 h 15 min played  ·  2 games  ·  1 day  ·  2 sessions": "2 h 15 min jugado  ·  2 juegos  ·  1 día  ·  2 sesiones",
        "BACK": "ATRÁS",
        "Quit The Technomancer and start Dead Cells?": "¿Salir de The Technomancer e iniciar Dead Cells?",
        "2 games in your GOG account · refreshed 11 Sep": "2 juegos en tu cuenta de GOG · actualizado 11 sep",
        "21 to 27 Dec": "21 al 27 dic",
        "Last played 3 months ago": "Última partida hace 3 meses",
        "Remove the game from the library?": "¿Quitar el juego de la biblioteca?",
    }
    for source, expected in cases.items():
        assert translate(source, "es-419") == expected


def test_json_pack_can_replace_the_builtin_table(monkeypatch, tmp_path):
    pack = {
        "code": "es-419",
        "label": "Español (Latinoamérica)",
        "strings": {"Settings": "Ajustes JSON", "Back": "Volver JSON"},
        "patterns": [["Version (.+)", "Versión JSON {0}"]],
    }
    (tmp_path / "es-419.json").write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(language_module, "PACK_DIR", tmp_path)
    language_module._COMPILED.clear()
    language_module._PACK_DATA.clear()
    try:
        assert translate("Settings", "es-419") == "Ajustes JSON"
        assert translate("Version 2", "es-419") == "Versión JSON 2"
        assert translate("Library", "es-419") == "Biblioteca", "built-in strings still fill gaps during migration"
    finally:
        language_module._COMPILED.clear()
        language_module._PACK_DATA.clear()
