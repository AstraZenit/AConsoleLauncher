import QtQuick
import "../core"
import "../sound"
import "../ui"

FocusScope {
    id: page

    objectName: "addGamePage"
    focus: true

    property var args: ({})
    readonly property var form: api.screens.add

    signal closeRequested
    signal installRequested(string source, string section)
    signal message(string text)

    readonly property var hints: editor.open ? editor.hints : confirm.open ? confirm.hints : [
        {
            glyph: "A",
            label: cards.currentRow ? cards.currentRow.action || "Select" : "Select",
            dim: !cards.currentRow || form.busy
        },
        {
            glyph: "B",
            label: "Back"
        }
    ]

    readonly property real sideMargin: Theme.dp(90)
    readonly property var row: cards.currentRow
    // One list, with no card titles.
    readonly property var groups: form.groups.length === 0 ? [] : [Object.assign({}, form.groups[0], {
            rows: [].concat.apply([], form.groups.map(function (g) {
                return g.rows;
            }))
        })]

    onArgsChanged: {
        if (!args.add)
            return;
        form.load();
        if (args.start)
            Qt.callLater(page.begin, args.start);
    }

    // The first setup's choices come here: a file to pick, or the stores to choose among.
    function begin(start) {
        if (start && start.indexOf("import:") === 0) {
            var key = start.slice(7).toLowerCase();
            activate(-1, {
                key: key
            });
            return;
        }
        if (start === "file") {
            activate(0, form.row(0));
            return;
        }
        for (var i = 0; i < form.rows.length; i++) {
            if (form.rows[i].key === "store") {
                cards.index = i;
                return;
            }
        }
    }

    function activate(index, row) {
        if (form.busy) {
            Sound.edge();
        } else if (row.key === "pick_file") {
            Sound.panel();
            editor.edit({
                type: "path",
                key: "pick_file",
                label: "Game file",
                value: ""
            }, function (path) {
                if (form.setFile(path))
                    pickRunner();
            });
        } else if (row.key === "store") {
            Sound.enter();
            const ready = row.available && row.loggedIn;
            if (ready)
                api.screens.sources.pick(row.source);
            page.installRequested(row.source, ready ? "install" : "source");
        } else if (row.key === "steam") {
            importSource("steam");
        } else if (row.key === "lutris") {
            importSource("lutris");
        } else if (row.key === "faugus") {
            importSource("faugus");
        } else if (row.key === "bring_back") {
            Sound.enter();
            cards.swapping = true;
            form.bringBack(row.game);
            cards.swapping = false;
            cards.land();
        }
    }

    function pickRunner() {
        var choices = form.runnerChoices;
        if (choices.length === 0) {
            form.cancel();
            page.message("No runner set up: add one under Settings › Emulators & Proton");
            Sound.edge();
            return;
        }
        editor.edit({
            type: "enum",
            key: "runner",
            label: "Runner",
            value: choices[form.runnerIndex],
            choices: choices
        }, function (name) {
            form.pickRunner(choices.indexOf(name));
            editor.prompt("Title of the game", form.pendingTitle(), function (title) {
                form.addGame(title) !== "" ? Sound.enter() : Sound.edge();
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
            Sound.edge();
            page.message(importName(key) + " was not found: " + err);
            return;
        }
        var games = gamesOf(key);
        if (!games) {
            Sound.panel();
            previewOf(key);
            return;
        }
        if (games.length === 0) {
            Sound.edge();
            page.message("Nothing new in " + importName(key));
            return;
        }
        importSourceKey = key;
        importSelection = ({});
        openImportMenu(key, games);
    }

    function chooseFromMenu(title, labels, acts, onAct) {
        editor.edit({
            type: "enum",
            key: "import_menu",
            label: title,
            value: labels[0],
            choices: labels
        }, function (value) {
            var i = labels.indexOf(String(value));
            if (i >= 0)
                onAct(acts[i]);
        });
    }

    function selectedCount(games) {
        return games.filter(function (g) {
            return importSelection[g.id] === true;
        }).length;
    }

    function openImportMenu(key, games) {
        var n = selectedCount(games);
        var opts = importOptions;
        var labels = ["Import all (" + games.length + ")", "Import selected (" + n + ")", (opts.launch ? "✓ " : "") + "Launch settings (Mako/vkBasalt → checks)", (opts.playtime ? "✓ " : "") + "Play time", (opts.artwork ? "✓ " : "") + "Artwork", "Select all games", "Clear selection"];
        var acts = ["all", "selected", "opt:launch", "opt:playtime", "opt:artwork", "sel-all", "sel-none"];
        games.forEach(function (g) {
            labels.push((importSelection[g.id] === true ? "✓ " : "• ") + g.title + (g.in_library ? "  (in library)" : ""));
            acts.push("toggle:" + g.id);
        });
        chooseFromMenu("Import from " + importName(key) + " · " + n + " selected", labels, acts, function (act) {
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
                Sound.edge();
                page.message("Select at least one game");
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
        Sound.enter();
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
            if (page.form.lutris && !page.form.busy)
                page.openImportFor("lutris");
        }
        function onFaugusChanged() {
            if (page.form.faugus && !page.form.busy)
                page.openImportFor("faugus");
        }
        function onSteamChanged() {
            if (page.form.steam && !page.form.busy)
                page.openImportFor("steam");
        }
    }

    Item {
        id: header

        anchors.top: parent.top
        anchors.topMargin: Theme.dp(36)
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: page.sideMargin
        anchors.rightMargin: page.sideMargin
        height: Theme.dp(88)

        Column {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.dp(4)

            Text {
                width: parent.width
                text: api.language.tr(("Add a game"), api.language.revision)
                color: Theme.text
                font.family: Theme.sans
                font.weight: Font.Bold
                font.pixelSize: Theme.sp(42)
                elide: Text.ElideRight
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: Theme.dp(14)
            }

            Text {
                width: parent.width
                visible: page.form.busy
                text: api.language.tr(("Reading the Lutris library…"), api.language.revision)
                color: Theme.textMuted
                font.family: Theme.sans
                font.pixelSize: Theme.sp(21)
                elide: Text.ElideRight
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: Theme.dp(14)
            }
        }
    }

    SettingsCards {
        id: cards

        anchors.top: header.bottom
        anchors.topMargin: Theme.dp(40)
        anchors.bottom: hintBar.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: page.sideMargin
        anchors.rightMargin: page.sideMargin
        focus: true
        columns: 1
        compact: true
        rows: page.form.rows
        groups: page.groups
        dimmed: editor.open || confirm.open

        onActivated: function (index, row) {
            page.activate(index, row);
        }
        onEscapedUp: Sound.edge()
        onEscapedDown: Sound.edge()
        onEscapedLeft: Sound.edge()

        Keys.onPressed: function (event) {
            if (event.isAutoRepeat)
                return;
            if (api.keys.isCancel(event)) {
                event.accepted = true;
                page.closeRequested();
            }
        }
    }

    HintBar {
        id: hintBar
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        z: 3
        sideMargin: page.sideMargin
        hints: page.hints
    }

    ValueEditor {
        id: editor

        anchors.fill: parent
        cards: cards
        overhang: 0
        floor: hintBar.y
        z: 2

        onClosed: cards.forceActiveFocus()
    }

    ConfirmDialog {
        id: confirm
        objectName: "dialog"
        anchors.fill: parent
        z: 4
        onClosed: cards.forceActiveFocus()
    }
}
