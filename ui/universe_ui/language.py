"""The interface language: the picker's rows, `ui-memory.json`'s saved code, and the translated strings.

The setting is shared by every look, like the graphics ones, and changes the running interface at once. The saved
key holds a language code (`en`, `es-419`, or any code found in `translations/<code>.json`); English is the source
language and the fallback for every string not in a language's dictionary.

Translation data lives in `translations_es.py` today. A JSON pack in `translations/<code>.json` is loaded instead
when present, with the same `{code, label, strings, patterns}` layout that `tools/export-translations` writes.
"""

import json
import re
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from .qt import Property
from .translations_es import ES_419, PATTERNS

LANGUAGE_KEY = "language"
DEFAULT_LANGUAGE = "en"
PACK_DIR = Path(__file__).with_name("translations")
# The selector's order. Each id is a BCP 47 tag; English stays first so an untouched profile opens as it always has.
_BUILTIN_LANGUAGES = (
    ("en", "English"),
    ("es-419", "Español (Latinoamérica)"),
)
_PACK_DATA = {}
_COMPILED = {}


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _discover_languages():
    """The built-in languages plus any JSON pack dropped into `translations/`, in order."""
    entries = list(_BUILTIN_LANGUAGES)
    seen = {code for code, _ in entries}
    if PACK_DIR.is_dir():
        for path in sorted(PACK_DIR.glob("*.json")):
            data = _read_json(path)
            if not isinstance(data, dict):
                continue
            code = str(data.get("code") or path.stem)
            label = str(data.get("label") or code)
            if code not in seen:
                entries.append((code, label))
                seen.add(code)
            _PACK_DATA[code] = data
    return tuple(entries)


LANGUAGES = _discover_languages()
CODES = tuple(code for code, _ in LANGUAGES)
LABELS = tuple(label for _, label in LANGUAGES)
DEFAULT_LABEL = LABELS[0]


def memory_file(path=None):
    import os

    from .screens.paths import universe_home

    return path or os.path.join(universe_home("STATE", ".local/state"), "ui-memory.json")


def normalize_language(value):
    """A supported code from a saved code, a label or a case-folded tag; `en` when unknown."""
    text = str(value or "").strip()
    folded = text.casefold()
    for code, label in LANGUAGES:
        if folded in (code.casefold(), label.casefold()):
            return code
    # A regional Spanish tag lands on Latin American Spanish.
    if folded.startswith("es"):
        return "es-419"
    if folded.startswith("en"):
        return "en"
    return DEFAULT_LANGUAGE


def label_for(code):
    return next((label for c, label in LANGUAGES if c == code), LABELS[0])


_MONTHS = {
    "January": "enero",
    "February": "febrero",
    "March": "marzo",
    "April": "abril",
    "May": "mayo",
    "June": "junio",
    "July": "julio",
    "August": "agosto",
    "September": "septiembre",
    "October": "octubre",
    "November": "noviembre",
    "December": "diciembre",
    "Jan": "ene",
    "Feb": "feb",
    "Mar": "mar",
    "Apr": "abr",
    "Jun": "jun",
    "Jul": "jul",
    "Aug": "ago",
    "Sep": "sep",
    "Sept": "sep",
    "Oct": "oct",
    "Nov": "nov",
    "Dec": "dic",
}
_MONTH_RE = re.compile(r"\b(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b")


def _dates(text):
    """Month names in a string that carries a date; any other text is left alone."""
    if not any(char.isdigit() for char in text):
        return text
    return _MONTH_RE.sub(lambda match: _MONTHS[match.group(1)], text)


def _pack(code):
    """The string table and compiled patterns of a language, from its JSON pack or the built-in Python table."""
    if code in _COMPILED:
        return _COMPILED[code]
    data = _PACK_DATA.get(code)
    if data is None:
        path = PACK_DIR / f"{code}.json"
        data = _read_json(path) if path.is_file() else None
        if isinstance(data, dict):
            _PACK_DATA[code] = data
    strings = dict(ES_419) if code == "es-419" else {}
    raw_patterns = list(PATTERNS) if code == "es-419" else []
    if isinstance(data, dict):
        extra = data.get("strings")
        if isinstance(extra, dict):
            strings.update({str(key): str(value) for key, value in extra.items()})
        if isinstance(data.get("patterns"), list):
            raw_patterns = [tuple(item) for item in data["patterns"] if isinstance(item, list) and len(item) == 2]
    compiled = []
    for pattern, replacement in raw_patterns:
        try:
            compiled.append((re.compile(str(pattern), re.DOTALL), str(replacement)))
        except re.error:
            continue
    _COMPILED[code] = (strings, compiled)
    return _COMPILED[code]


def _pattern(text, patterns):
    """A formatted or concatenated source string translated through the known dynamic templates."""
    for pattern, replacement in patterns:
        match = pattern.fullmatch(text)
        if match is not None:
            values = tuple("" if value is None else value for value in match.groups())
            return _dates(replacement.format(*values))
    return None


def _translate(source, table, patterns):
    found = table.get(source)
    if found is not None:
        return found
    stripped = source.strip()
    if stripped != source:
        found = table.get(stripped)
        if found is not None:
            return source[: len(source) - len(source.lstrip())] + found + source[len(source.rstrip()) :]
    dynamic = _pattern(source, patterns)
    if dynamic is not None:
        return dynamic
    # A label QML uppercased or title-cased before asking for its translation: look up the cased forms too.
    if any(char.isalpha() for char in source):
        forms = (source.lower(), source.capitalize(), source.title())
        for form in dict.fromkeys(forms):
            if form == source:
                continue
            found = table.get(form)
            if found is not None:
                return found.upper() if source.isupper() else found
            dynamic = _pattern(form, patterns)
            if dynamic is not None:
                return dynamic.upper() if source.isupper() else dynamic
    # A composite the whole dictionary does not hold: translate each line, sentence and ` · ` piece on its own.
    for separator in ("\n", "  ·  ", " · ", " | "):
        if separator in source:
            parts = source.split(separator)
            if len(parts) > 1:
                return separator.join(_translate(part, table, patterns) for part in parts)
    head, separator, tail = source.partition(". ")
    if separator:
        return _translate(head, table, patterns) + separator + _translate(tail, table, patterns)
    return _dates(source)


def translate(text, code):
    """`text` in the language `code`: its dictionary's entry, a dynamic template's result, else `text` itself."""
    source = str(text)
    resolved = normalize_language(code)
    if resolved == DEFAULT_LANGUAGE or source == "":
        return source
    table, patterns = _pack(resolved)
    if not table and not patterns:
        return source
    return _translate(source, table, patterns)


class Language(QObject):
    changed = Signal()

    def __init__(self, memory, code="", parent=None):
        super().__init__(parent)
        self._memory = memory
        saved = code or (memory.get(LANGUAGE_KEY) if memory is not None else "")
        self._code = normalize_language(saved)
        self._revision = 0

    @Slot(str, result=str)
    def translate(self, text):
        return translate(text, self._code)

    @Slot("QVariant", int, result=str)
    def tr(self, text, revision=0):
        # `revision` is read by QML bindings so they follow a language change through one dependency.
        if text is None:
            return ""
        return translate(str(text), self._code)

    @Slot(str)
    def setCode(self, value):
        code = normalize_language(value)
        if code == self._code:
            return
        self._code = code
        if self._memory is not None:
            self._memory.set(LANGUAGE_KEY, code)
        self._revision += 1
        self.changed.emit()

    @Slot(str)
    def set(self, value):
        self.setCode(value)

    code = Property(str, lambda self: self._code, notify=changed)
    label = Property(str, lambda self: label_for(self._code), notify=changed)
    labels = Property("QStringList", lambda self: list(LABELS), constant=True)
    codes = Property("QStringList", lambda self: list(CODES), constant=True)
    names = Property("QVariantMap", lambda self: dict(LANGUAGES), constant=True)
    # A changing value QML bindings can depend on: passing it to `api.language.tr(text, revision)` retranslates live.
    revision = Property(int, lambda self: self._revision, notify=changed)
