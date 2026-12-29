from collections.abc import Callable

from PySide6.QtCore import Signal, Slot

from ..qt import Property
from .settings import RowsForm, _group, _row, launch_cards, screen_label


def build_launch(client, screen_mode):
    """The global Launch page, as the core's launch form lists it: Display and Overlay, then behind the gate the scaling,
    environment, programs, folders, keys, desktop and Proton builds cards."""
    mode = screen_mode()
    screen = " ".join(p for p in (str(mode.get("screen") or ""), screen_label(mode)) if p)
    rows, groups = [], []
    launch_cards(client.form("launch", "", mode), rows, groups, mode, client.gpu())
    row = _row(
        "Import",
        "import_from",
        "Import from:",
        "enum",
        "Steam",
        choices=["Steam", "Faugus", "Lutris"],
        detail="Choose the games to import and what to bring: Steam's launch options, Proton tool, prefix and shortcuts, Faugus's launch settings, or Lutris's games.",
    )
    row.update(display="Steam, Faugus, Lutris")
    rows.append(row)
    groups.append(_group("Import", [len(rows) - 1], caps=True))
    return rows, groups, screen


class LaunchForm(RowsForm):
    screenChanged = Signal()

    def __init__(self, client, screen_mode: Callable[[], dict] = dict, parent=None):
        super().__init__(client, parent)
        self._screen_mode = screen_mode
        self._screen = ""

    @Slot()
    def load(self):
        rows, groups, self._screen = build_launch(self._client, self._screen_mode)
        self.screenChanged.emit()
        self._set_rows(rows, groups)

    def _write(self, row, payload):
        return self._client.setField("launch", "", row["field"], payload)

    def _reload(self, row):
        self.load()

    @Slot(result=bool)
    def importSteam(self):
        """Copy every Steam game's launch settings and non-Steam shortcuts into the library."""
        if self._busy:
            return False

        def done(result, error):
            if error:
                self._client.notice.emit(f"Steam import failed: {error}")
                return
            ids = [str(i) for i in (result or [])]
            self._client.libraryChanged.emit([])
            if ids:
                self._client.mediaRefreshMany(ids)
            self.load()
            self._client.notice.emit(f"Imported {len(ids)} game{'' if len(ids) == 1 else 's'} from Steam")

        self._run(lambda: self._client.core.scan("steam"), done)
        return True

    @Slot(str, result=bool)
    def importFrom(self, source):
        if source == "Steam":
            return self.importSteam()
        if source == "Faugus":
            return self.importFaugus()
        if source == "Lutris":
            return self.importLutris()
        return False

    @Slot(result=bool)
    def importLutris(self):
        """Bring Lutris's installed games into the library."""
        if self._busy:
            return False

        def done(report, error):
            if error:
                self._client.notice.emit(f"Lutris import failed: {error}")
                return
            ids = [str(i) for i in (report or {}).get("imported") or []]
            hours = round(sum(float(h) for h in ((report or {}).get("hours_imported") or {}).values()))
            self._client.libraryChanged.emit([])
            if ids:
                self._client.mediaRefreshMany(ids)
            self.load()
            self._client.notice.emit(f"Imported {len(ids)} game{'' if len(ids) == 1 else 's'} from Lutris" + (f" · {hours} h of play" if hours else ""))

        self._run(lambda: self._client.core.import_lutris(True), done)
        return True

    @Slot(result=bool)
    def importFaugus(self):
        """Bring Faugus Launcher's configured games into the library."""
        if self._busy:
            return False

        def done(report, error):
            if error:
                self._client.notice.emit(f"Faugus import failed: {error}")
                return
            ids = [str(i) for i in (report or {}).get("imported") or []]
            hours = round(sum(float(h) for h in ((report or {}).get("hours_imported") or {}).values()))
            self._client.libraryChanged.emit([])
            if ids:
                self._client.mediaRefreshMany(ids)
            self.load()
            self._client.notice.emit(f"Imported {len(ids)} game{'' if len(ids) == 1 else 's'} from Faugus" + (f" · {hours} h of play" if hours else ""))

        self._run(lambda: self._client.core.import_faugus(True), done)
        return True

    screen = Property(str, lambda self: self._screen, notify=screenChanged)
