import QtQuick
import "Forms.js" as Forms

// Add a game: a file on this machine, a store, or what Lutris already has. The look draws `content` in `rows`.
FocusScope {
    id: page

    objectName: "addGamePage"

    required property Item rows

    property var shell: null
    property var args: ({})
    signal closeRequested
    focus: true

    readonly property var form: api.screens.add
    readonly property var currentRow: rows.currentRow
    readonly property var content: Forms.grouped(form.groups, form.rows, function (src, i) {
        return Object.assign({}, src, {
            form: i
        });
    })

    Component.onCompleted: form.load()

    onArgsChanged: if (args.start)
        Qt.callLater(page.begin, args.start)

    // The first setup's choices come here: a file to pick, or the stores to choose among.
    function begin(start) {
        if (start && start.indexOf("import:") === 0) {
            var key = start.slice(7).toLowerCase();
            var at = content.findIndex(function (r) {
                return r.key === key;
            });
            if (at >= 0) {
                land(at);
                activate(at, content[at]);
            }
            return;
        }
        var i = content.findIndex(function (r) {
            return r.key === (start === "file" ? "pick_file" : "store");
        });
        if (i < 0)
            return;
        land(i);
        if (start === "file")
            activate(i, content[i]);
    }
    // The cursor on row `i` of `content`.
    function land(i) {
        rows.index = i;
    }

    function activate(index, row) {
        if (form.busy) {
            shell.play("edge");
        } else if (row.key === "pick_file") {
            shell.play("ok");
            shell.browse({
                title: "Game file",
                path: "",
                files: true
            }, function (path) {
                if (path !== null && form.setFile(path))
                    pickRunner();
            });
        } else if (row.key === "store") {
            shell.play("ok");
            if (row.available && row.loggedIn) {
                api.screens.sources.pick(row.source);
                shell.push("pages/InstallPage.qml", {});
            } else
                shell.push("pages/FormPage.qml", {
                    source: row.source
                });
        } else if (row.key === "steam") {
            importSource("steam");
        } else if (row.key === "lutris") {
            importSource("lutris");
        } else if (row.key === "faugus") {
            importSource("faugus");
        } else if (row.key === "bring_back") {
            shell.play("ok");
            form.bringBack(row.game);
        }
    }

    function pickRunner() {
        var choices = form.runnerChoices;
        if (choices.length === 0) {
            form.cancel();
            shell.play("edge");
            shell.showToast("No runner set up: add one under " + shell.settingsName + " › Emulators & Proton");
            return;
        }
        shell.pick({
            title: "Runner",
            choices: choices,
            index: form.runnerIndex
        }, function (i) {
            if (i < 0) {
                form.cancel();
                return;
            }
            form.pickRunner(i);
            shell.prompt({
                title: "Title of the game",
                value: form.pendingTitle()
            }, function (title) {
                if (title === null)
                    form.cancel();
                else
                    shell.play(form.addGame(title) !== "" ? "ok" : "edge");
            });
        });
    }

    property var importSelection: ({})
    property var importOptions: ({
            launch: true,
            playtime: true,
            artwork: true
        })
    property string importSourceKey: ""

    function gamesOf(key) {
        return key === "steam" ? form.steam : key === "lutris" ? form.lutris : form.faugus;
    }

    function importErrorOf(key) {
        return key === "steam" ? form.steamError : key === "lutris" ? form.lutrisError : form.faugusError;
    }

    function importName(key) {
        return key === "steam" ? "Steam" : key === "lutris" ? "Lutris" : "Faugus";
    }

    function previewOf(key) {
        if (key === "steam")
            form.previewSteam();
        else if (key === "lutris")
            form.previewLutris();
        else
            form.previewFaugus();
    }

    function importSource(key) {
        var err = importErrorOf(key);
        if (err !== "") {
            shell.play("edge");
            shell.showToast(importName(key) + " was not found: " + err);
            return;
        }
        var games = gamesOf(key);
        if (!games) {
            shell.play("ok");
            previewOf(key);
            return;
        }
        if (games.length === 0) {
            shell.play("edge");
            shell.showToast("Nothing new in " + importName(key));
            return;
        }
        importSourceKey = key;
        importSelection = ({});
        openImportMenu(key, games);
    }

    function importSelectedCount(games) {
        return games.filter(function (g) {
            return importSelection[g.id] === true;
        }).length;
    }

    function openImportMenu(key, games) {
        var n = importSelectedCount(games);
        var opts = importOptions;
        var items = [
            {
                label: "Import all (" + games.length + ")",
                act: "all"
            },
            {
                label: "Import selected (" + n + ")",
                act: "selected"
            },
            {
                label: (opts.launch ? "✓ " : "") + "Launch settings (Mako/vkBasalt → checks)",
                act: "opt:launch",
                gap: true
            },
            {
                label: (opts.playtime ? "✓ " : "") + "Play time",
                act: "opt:playtime"
            },
            {
                label: (opts.artwork ? "✓ " : "") + "Artwork",
                act: "opt:artwork"
            },
            {
                label: "Select all games",
                act: "sel-all",
                gap: true
            },
            {
                label: "Clear selection",
                act: "sel-none"
            }
        ];
        games.forEach(function (g) {
            items.push({
                label: (importSelection[g.id] === true ? "✓ " : "• ") + g.title + (g.in_library ? "  (in library)" : ""),
                act: "toggle:" + g.id
            });
        });
        shell.menu("Import from " + importName(key) + "  ·  " + n + " selected", items, function (act) {
            handleImportMenu(key, games, act);
        });
    }

    function openImportFor(key) {
        if (page.form.busy || page.importSourceKey !== key)
            return;
        var games = gamesOf(key);
        if (games && games.length > 0)
            openImportMenu(key, games);
    }

    function handleImportMenu(key, games, act) {
        if (!act)
            return;
        if (act === "all") {
            runImport(key, games.map(function (g) {
                return g.id;
            }));
            return;
        }
        if (act === "selected") {
            var ids = games.filter(function (g) {
                return importSelection[g.id] === true;
            }).map(function (g) {
                return g.id;
            });
            if (ids.length === 0) {
                shell.play("edge");
                shell.showToast("Select at least one game");
                openImportMenu(key, games);
                return;
            }
            runImport(key, ids);
            return;
        }
        if (act === "opt:launch" || act === "opt:playtime" || act === "opt:artwork") {
            var which = act.slice(4);
            var next = Object.assign({}, importOptions);
            next[which] = !next[which];
            importOptions = next;
            openImportMenu(key, games);
            return;
        }
        if (act === "sel-all") {
            var all = {};
            games.forEach(function (g) {
                all[g.id] = true;
            });
            importSelection = all;
            openImportMenu(key, games);
            return;
        }
        if (act === "sel-none") {
            importSelection = ({});
            openImportMenu(key, games);
            return;
        }
        if (act.indexOf("toggle:") === 0) {
            var id = act.slice(7);
            var sel = Object.assign({}, importSelection);
            if (sel[id])
                delete sel[id];
            else
                sel[id] = true;
            importSelection = sel;
            openImportMenu(key, games);
        }
    }

    function runImport(key, ids) {
        shell.play("ok");
        var o = importOptions;
        importSelection = ({});
        importSourceKey = "";
        if (key === "steam")
            form.importSteam(ids, o.launch, o.playtime, o.artwork);
        else if (key === "lutris")
            form.importLutris(ids, o.launch, o.playtime, o.artwork);
        else
            form.importFaugus(ids, o.launch, o.playtime, o.artwork);
    }

    function importLutris() {
        importSource("lutris");
    }

    function importFaugus() {
        importSource("faugus");
    }

    function importSteam() {
        importSource("steam");
    }

    Connections {
        target: page.form
        // A preview that just came back answers the press that asked for it.
        function onLutrisChanged() {
            if (page.form.lutris && !page.form.busy && page.currentRow && page.currentRow.key === "lutris" && page.rows.activeFocus)
                page.openImportFor("lutris");
        }
        function onFaugusChanged() {
            if (page.form.faugus && !page.form.busy && page.currentRow && page.currentRow.key === "faugus" && page.rows.activeFocus)
                page.openImportFor("faugus");
        }
        function onSteamChanged() {
            if (page.form.steam && !page.form.busy && page.currentRow && page.currentRow.key === "steam" && page.rows.activeFocus)
                page.openImportFor("steam");
        }
    }
}
