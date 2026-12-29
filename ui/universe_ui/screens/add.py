import os

from PySide6.QtCore import Signal, Slot

from ..qt import QVARIANT, Property
from .runners import _found, suggested_title
from .settings import RowsForm, _group, _plural, _row, login_words

LINUX_EXTENSIONS = {"", "sh", "x86_64", "x86", "appimage"}


def runner_candidates(runners, path):
    path = str(path or "").rstrip("/")
    ext = "" if os.path.isdir(path) else os.path.splitext(path)[1].lstrip(".").casefold()

    def matches(runner):
        if runner.get("kind") == "linux":
            return ext in LINUX_EXTENSIONS
        return ext in {e.casefold() for e in runner.get("extensions") or []}

    kinds = {"proton": 0, "wine": 1}
    # A recomp plays one dump: it is picked on the game's own Runner once the game is in the library.
    runners = [r for r in runners if not r.get("plays")]
    return sorted(runners, key=lambda r: (not matches(r), not _found(r), kinds.get(r.get("kind"), 2), r.get("name", r["id"]).lower()))


def _source_status(source):
    if not source.get("available", True) or not source.get("enabled", True):
        return "Not set up", "Set up"
    if not source.get("logged_in"):
        words = login_words(source)
        return words["signed_out"], words["go"]
    user = source.get("user") or ""
    return f"Signed in as {user}" if user else "Signed in", "Open"


class AddGameForm(RowsForm):
    message = Signal(str)
    failed = Signal(str)
    pendingChanged = Signal()
    lutrisChanged = Signal()
    faugusChanged = Signal()
    steamChanged = Signal()

    def __init__(self, client, parent=None):
        super().__init__(client, parent)
        self._pending = None
        self._candidates = []
        self._runner = -1
        self._lutris = None
        self._lutris_error = ""
        self._faugus = None
        self._faugus_error = ""
        self._steam = None
        self._steam_error = ""

    @Slot()
    def load(self):
        rows = [
            {
                **_row("Add a game", "pick_file", "Pick a game file…", "action", ""),
                "display": "",
                "action": "Pick a file",
                "detail": "A program or a ROM: the runner and the title are proposed from the file.",
            }
        ]
        groups = [_group("", [0])]
        stores = []
        for source in self._client.sources():
            status, action = _source_status(source)
            row = _row("Stores", "store", source.get("name", source["id"]), "action", "", module=source["id"])
            row.update(
                display=status,
                action=action,
                source=source["id"],
                loggedIn=bool(source.get("logged_in")),
                available=bool(source.get("available", True) and source.get("enabled", True)),
            )
            stores.append(len(rows))
            rows.append(row)
        if stores:
            groups.append(_group("Stores", stores, caps=True))
        rows.append(
            {
                **_row("Steam", "steam", "Import from Steam", "action", ""),
                "display": self._steam_display(),
                "action": "Import",
                "detail": "Steam's installed games, with their launch options, Proton tool and prefix; pick all, some or one.",
            }
        )
        groups.append(_group("Steam", [len(rows) - 1], caps=True))
        rows.append(
            {
                **_row("Lutris", "lutris", "Import from Lutris", "action", ""),
                "display": self._lutris_display(),
                "action": "Import",
                "detail": "Lutris's games, with their hours and artwork; pick all, some or one.",
            }
        )
        groups.append(_group("Lutris", [len(rows) - 1], caps=True))
        rows.append(
            {
                **_row("Faugus", "faugus", "Import from Faugus", "action", ""),
                "display": self._faugus_display(),
                "action": "Import",
                "detail": "Faugus's games, with their launch settings and hours; pick all, some or one. Mako, vkBasalt and MangoHud become launch checks.",
            }
        )
        groups.append(_group("Faugus", [len(rows) - 1], caps=True))
        away = self._bring_back_rows()
        if away:
            groups.append(_group("Bring back", list(range(len(rows), len(rows) + len(away))), caps=True))
            rows.extend(away)
        self._set_rows(rows, groups)

    def _bring_back_rows(self):
        hidden = [g for g in self._client.list(["id", "title", "hidden"]) if g.get("hidden")]
        rows = []
        for game in sorted(hidden + self._client.removed(), key=lambda g: g.get("title", g["id"]).casefold()):
            removed = bool(game.get("removed"))
            row = _row("Bring back", "bring_back", game.get("title", game["id"]), "action", "")
            row.update(
                display="Removed" if removed else "Hidden",
                action="Bring back",
                detail="Comes back with its recordings." if removed else "",
                game=game["id"],
            )
            rows.append(row)
        return rows

    @Slot(str)
    def bringBack(self, ident):
        game = self._client.game(ident)
        if game.get("removed"):
            kept = self._client.restore(ident)
            back = kept is not None
        else:
            kept = []
            back = bool(game) and self._client.set(ident, "hidden", "false")
            if back:
                self._client.libraryChanged.emit([ident])
        self.load()
        if back:
            archived = f" · {_plural(len(kept), 'recording')} {'stays' if len(kept) == 1 else 'stay'} archived" if kept else ""
            self.message.emit(f"{game.get('title', ident)} is back in the library{archived}")

    def _list_display(self, games, error):
        if error:
            return "Not found"
        if games is None:
            return ""
        n = len(games)
        return f"{n} game{'' if n == 1 else 's'} to import" if n else "Nothing new"

    def _lutris_display(self):
        return self._list_display(self._lutris, self._lutris_error)

    def _faugus_display(self):
        return self._list_display(self._faugus, self._faugus_error)

    def _steam_display(self):
        return self._list_display(self._steam, self._steam_error)

    @Slot(str, result=bool)
    def setFile(self, path):
        path = str(path or "")
        if not path:
            return False
        self._candidates = runner_candidates(self._client.runners(), path)
        self._pending = {"file": path}
        self._runner = 0 if self._candidates else -1
        self.pendingChanged.emit()
        return True

    @Slot(int)
    def pickRunner(self, index):
        if 0 <= index < len(self._candidates):
            self._runner = index
            self.pendingChanged.emit()

    @Slot(result=str)
    def pendingTitle(self):
        return suggested_title(self._pending["file"]) if self._pending else ""

    @Slot(str, result=str)
    def addGame(self, title):
        if not self._pending or self._runner < 0:
            return ""
        runner = self._candidates[self._runner]
        pending, self._pending = self._pending, None
        self.pendingChanged.emit()
        ident = self._client.addGame(runner["id"], pending["file"], title.strip())
        if ident:
            self.message.emit(f"Added {title.strip() or ident} through {runner.get('name', runner['id'])}")
        return ident

    @Slot()
    def cancel(self):
        self._pending = None
        self.pendingChanged.emit()

    @Slot()
    def previewLutris(self):
        if self._busy:
            return

        def done(report, error):
            self._lutris, self._lutris_error = (list(report or []) if not error else None), error or ""
            self.lutrisChanged.emit()
            self.load()

        self._run(self._client.core.lutris_candidates, done)

    def _ids(self, ids):
        if ids is None:
            return None
        if isinstance(ids, str):
            return [i for i in ids.splitlines() if i]
        return [str(i) for i in ids]

    def _import_done(self, label, artwork):
        def done(report, error):
            self.load()
            if error:
                self.failed.emit(f"{label} import failed: {error}")
                return
            rows = report if isinstance(report, list) else list((report or {}).get("imported") or [])
            hours = round(sum(float(h) for h in (((report or {}).get("hours_imported") or {}) if isinstance(report, dict) else {}).values()))
            ids = [str(i) for i in rows]
            self._client.libraryChanged.emit([])
            if artwork and ids:
                self._client.mediaRefreshMany(ids)
            self.message.emit(f"Imported {len(ids)} game{'' if len(ids) == 1 else 's'} from {label}" + (f" · {hours} h of play" if hours else ""))

        return done

    @Slot("QVariant", bool, bool, bool)
    def importLutris(self, ids=None, launch=True, playtime=True, artwork=True):
        if self._busy or self._lutris is None:
            return
        picked = self._ids(ids)
        self._run(lambda: self._client.core.import_lutris_with(True, picked, bool(launch), bool(playtime), bool(artwork)), self._import_done("Lutris", artwork))
        self._lutris = None
        self.lutrisChanged.emit()

    @Slot()
    def previewFaugus(self):
        if self._busy:
            return

        def done(report, error):
            self._faugus, self._faugus_error = (list(report or []) if not error else None), error or ""
            self.faugusChanged.emit()
            self.load()

        self._run(self._client.core.faugus_candidates, done)

    @Slot("QVariant", bool, bool, bool)
    def importFaugus(self, ids=None, launch=True, playtime=True, artwork=True):
        if self._busy or self._faugus is None:
            return
        picked = self._ids(ids)
        self._run(lambda: self._client.core.import_faugus_with(True, picked, bool(launch), bool(playtime), bool(artwork)), self._import_done("Faugus", artwork))
        self._faugus = None
        self.faugusChanged.emit()

    @Slot()
    def previewSteam(self):
        if self._busy:
            return

        def done(report, error):
            self._steam, self._steam_error = (list(report or []) if not error else None), error or ""
            self.steamChanged.emit()
            self.load()

        self._run(lambda: self._client.core.source_candidates("steam"), done)

    @Slot("QVariant", bool, bool, bool)
    def importSteam(self, ids=None, launch=True, playtime=True, artwork=True):
        if self._busy or self._steam is None:
            return
        picked = self._ids(ids) or []

        def done(imported, error):
            self.load()
            if error:
                self.failed.emit(f"Steam import failed: {error}")
                return
            found = [str(i) for i in (imported or [])]
            self._client.libraryChanged.emit([])
            if artwork and found:
                self._client.mediaRefreshMany(found)
            self.message.emit(f"Imported {len(found)} game{'' if len(found) == 1 else 's'} from Steam")

        self._run(lambda: self._client.core.scan_selected("steam", picked, bool(launch)), done)
        self._steam = None
        self.steamChanged.emit()

    pendingFile = Property(str, lambda self: self._pending["file"] if self._pending else "", notify=pendingChanged)
    runnerChoices = Property(list, lambda self: [r.get("name", r["id"]) for r in self._candidates], notify=pendingChanged)
    runnerIds = Property(list, lambda self: [r["id"] for r in self._candidates], notify=pendingChanged)
    runnerIndex = Property(int, lambda self: self._runner, notify=pendingChanged)
    lutris = Property(QVARIANT, lambda self: list(self._lutris) if self._lutris is not None else None, notify=lutrisChanged)
    lutrisError = Property(str, lambda self: self._lutris_error, notify=lutrisChanged)
    faugus = Property(QVARIANT, lambda self: list(self._faugus) if self._faugus is not None else None, notify=faugusChanged)
    faugusError = Property(str, lambda self: self._faugus_error, notify=faugusChanged)
    steam = Property(QVARIANT, lambda self: list(self._steam) if self._steam is not None else None, notify=steamChanged)
    steamError = Property(str, lambda self: self._steam_error, notify=steamChanged)
