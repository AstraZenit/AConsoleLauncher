import QtQuick
import QtQuick.Window
import "core"
import "kit" as Kit
import "ui"

Window {
    id: overlay
    objectName: "homeOverlay"

    readonly property real unit: Math.max(0.66, height / 1080)

    color: "transparent"
    flags: Qt.FramelessWindowHint
    title: "Universe home"
    visible: false

    Loader {
        anchors.fill: parent
        source: api.theme.overlay
        focus: !quick.visible
    }

    Rectangle {
        id: quick
        objectName: "quickOverlay"
        visible: overlay.quickOpen
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 80 * overlay.unit
        width: Math.min(parent.width * 0.46, 560 * overlay.unit)
        height: col.implicitHeight + 40 * overlay.unit
        radius: 24 * overlay.unit
        color: (api.theme.card && api.theme.card.fill) || "#1b1d24"
        border.width: 1
        border.color: (api.theme.card && api.theme.card.edge) || Qt.rgba(1, 1, 1, 0.16)
        z: 20
        focus: visible
        onVisibleChanged: {
            if (visible)
                forceActiveFocus();
        }
        property int selected: 0
        property int gamePercent: 100

        function adjust(dir) {
            if (selected === 0) {
                api.home.volume(dir > 0 ? "up" : "down", 5);
            } else {
                gamePercent = Math.max(0, Math.min(100, gamePercent + (dir > 0 ? 5 : -5)));
                api.home.gameVolume(dir > 0 ? "up" : "down", 5);
            }
        }

        Keys.onPressed: function (event) {
            if (event.key === Qt.Key_Escape || event.key === Qt.Key_Backspace || event.key === Qt.Key_Home) {
                api.home.closeQuickOverlayPanel();
                event.accepted = true;
            } else if (event.key === Qt.Key_Up) {
                selected = Math.max(0, selected - 1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Down) {
                selected = Math.min(1, selected + 1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Left) {
                adjust(-1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Right) {
                adjust(1);
                event.accepted = true;
            }
        }

        Column {
            id: col
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: 22 * overlay.unit
            spacing: 14 * overlay.unit

            Text {
                text: "Quick controls"
                color: (api.theme.card && api.theme.card.text) || "#ffffff"
                font.pixelSize: 24 * overlay.unit
                font.bold: true
            }

            Repeater {
                model: [
                    {
                        label: "PC volume",
                        value: api.home.volumePercent,
                        muted: api.home.muted
                    },
                    {
                        label: "Game volume",
                        value: quick.gamePercent,
                        muted: false
                    }
                ]
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: col.width
                    height: 58 * overlay.unit
                    radius: 14 * overlay.unit
                    color: quick.selected === index ? Qt.rgba(1, 1, 1, 0.10) : "transparent"
                    border.width: quick.selected === index ? 1 : 0
                    border.color: (api.theme.card && api.theme.card.edge) || Qt.rgba(1, 1, 1, 0.18)

                    Row {
                        anchors.fill: parent
                        anchors.margins: 12 * overlay.unit
                        spacing: 12 * overlay.unit
                        Text {
                            width: 140 * overlay.unit
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.label
                            color: (api.theme.card && api.theme.card.text) || "#ffffff"
                            font.pixelSize: 18 * overlay.unit
                        }
                        Rectangle {
                            width: parent.width - 220 * overlay.unit
                            height: 10 * overlay.unit
                            radius: 5 * overlay.unit
                            anchors.verticalCenter: parent.verticalCenter
                            color: Qt.rgba(1, 1, 1, 0.12)
                            Rectangle {
                                width: parent.width * Math.max(0, Math.min(100, modelData.value)) / 100
                                height: parent.height
                                radius: parent.radius
                                color: (api.theme.card && api.theme.card.accent) || "#7fd7ff"
                            }
                        }
                        Text {
                            width: 48 * overlay.unit
                            anchors.verticalCenter: parent.verticalCenter
                            horizontalAlignment: Text.AlignRight
                            text: modelData.muted ? "Mute" : (modelData.value + "%")
                            color: (api.theme.card && api.theme.card.sub) || "#cfcfcf"
                            font.pixelSize: 16 * overlay.unit
                        }
                    }
                }
            }

            Text {
                text: "Hold HOME: open · Left/Right: adjust · B/Home: close"
                color: (api.theme.card && api.theme.card.sub) || "#cfcfcf"
                font.pixelSize: 14 * overlay.unit
            }
        }
    }

    readonly property bool quickOpen: api.home.quickOpen
    property int gameVol: 100

    // Alone over the game, and for an installed theme whose QML cannot open it, HOME is answered here: the overlay opens and closes.
    Connections {
        target: api.home
        enabled: api.home.overlayOnly || api.theme.installed
        function onPressed() {
            if (overlay.quickOpen) {
                api.home.closeQuickOverlayPanel();
                return;
            }
            if (api.home.open)
                api.home.closeDock();
            else if (api.home.shown !== "game")
                return;
            else if (api.theme.holdMs > 0)
                api.home.toLauncher();
            else
                api.home.openDock();
        }
    }

    // An unlock over the game, whichever look: Home keeps the window painted (and the game's input) while it shows.
    Column {
        id: unlocks
        objectName: "unlocks"

        readonly property real s: overlay.height > 0 ? overlay.height / 1080 : 1

        readonly property var look: api.theme.card

        anchors.top: api.theme.unlockTop ? parent.top : undefined
        anchors.bottom: api.theme.unlockTop ? undefined : parent.bottom
        anchors.topMargin: 36 * s
        anchors.bottomMargin: 36 * s + ask.fromBottom
        anchors.right: parent.right
        anchors.rightMargin: 36 * s + ask.fromRight
        spacing: 12 * s
        z: 5

        Repeater {
            objectName: "unlockCards"

            model: ListModel {
                id: shown
            }

            Rectangle {
                id: card

                readonly property string own: api.theme.unlockCard

                width: 560 * unlocks.s
                height: 104 * unlocks.s
                radius: 20 * unlocks.s
                color: own === "" ? unlocks.look.fill || "#1b1d24" : "transparent"
                border.width: own === "" ? 1 : 0
                border.color: unlocks.look.edge || Qt.rgba(1, 1, 1, 0.16)
                opacity: 0

                Component.onCompleted: life.start()

                SequentialAnimation {
                    id: life
                    NumberAnimation {
                        target: card
                        property: "opacity"
                        to: 1
                        duration: 220
                        easing.type: Easing.OutCubic
                    }
                    // The fades and a margin: the whole card sits inside the overlay's lift.
                    PauseAnimation {
                        duration: api.home.bannerMs - 700
                    }
                    NumberAnimation {
                        target: card
                        property: "opacity"
                        to: 0
                        duration: 300
                    }
                    ScriptAction {
                        // Removing the card ends this script: the word goes first.
                        script: {
                            api.home.bannerDone();
                            shown.remove(0);
                        }
                    }
                }

                Loader {
                    anchors.fill: parent
                    source: card.own
                    onLoaded: {
                        item.name = model.name;
                        item.description = model.description;
                        item.icon = model.icon;
                        item.rarityText = model.rarityText;
                        if ("grade" in item)
                            item.grade = model.grade || "";
                        item.unit = Qt.binding(() => unlocks.s);
                        item.shown = Qt.binding(() => card.opacity);
                    }
                }

                AchievementBadge {
                    id: badge
                    visible: card.own === ""
                    anchors.left: parent.left
                    anchors.leftMargin: 18 * unlocks.s
                    anchors.verticalCenter: parent.verticalCenter
                    width: 68 * unlocks.s
                    height: width
                    icon: model.icon
                    color: Qt.alpha(unlocks.look.ink || "white", 0.1)
                    tint: unlocks.look.ink || Theme.text
                }

                Column {
                    visible: card.own === ""
                    anchors.left: badge.right
                    anchors.leftMargin: 18 * unlocks.s
                    anchors.right: parent.right
                    anchors.rightMargin: 22 * unlocks.s
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4 * unlocks.s

                    Text {
                        text: api.language.tr((api.theme.unlocked + (model.rarityText !== "" ? "  ·  " + model.rarityText : "")), api.language.revision)
                        color: unlocks.look.muted || Qt.rgba(0.949, 0.953, 0.961, 0.6)
                        font.family: unlocks.look.family || Theme.sans
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.5 * unlocks.s
                        font.pixelSize: 15 * unlocks.s
                    }

                    Text {
                        width: parent.width
                        text: api.language.tr((model.name), api.language.revision)
                        color: unlocks.look.ink || "#f2f3f5"
                        font.family: unlocks.look.family || Theme.sans
                        font.weight: Font.DemiBold
                        font.pixelSize: 26 * unlocks.s
                        elide: Text.ElideRight
                        fontSizeMode: Text.HorizontalFit
                        minimumPixelSize: Theme.dp(14)
                    }

                    Text {
                        width: parent.width
                        visible: text !== ""
                        text: api.language.tr((model.description), api.language.revision)
                        color: unlocks.look.muted || Qt.rgba(0.949, 0.953, 0.961, 0.66)
                        font.family: unlocks.look.family || Theme.sans
                        font.pixelSize: 18 * unlocks.s
                        elide: Text.ElideRight
                        fontSizeMode: Text.HorizontalFit
                        minimumPixelSize: Theme.dp(14)
                    }
                }
            }
        }

        Rectangle {
            anchors.right: parent.right
            visible: api.home.bannersWaiting > 0
            width: moreText.implicitWidth + 44 * unlocks.s
            height: 48 * unlocks.s
            radius: height / 2
            color: unlocks.look.fill || "#1b1d24"
            border.width: 1
            border.color: unlocks.look.edge || Qt.rgba(1, 1, 1, 0.16)

            Text {
                id: moreText
                anchors.centerIn: parent
                text: api.language.tr(("+" + api.home.bannersWaiting + " more unlocked"), api.language.revision)
                color: unlocks.look.ink || Qt.rgba(0.949, 0.953, 0.961, 0.8)
                font.family: unlocks.look.family || Theme.sans
                font.weight: Font.DemiBold
                font.pixelSize: 18 * unlocks.s
            }
        }

        Connections {
            target: api.home
            function onAchievementUnlocked(item) {
                shown.append({
                    name: item.name,
                    description: item.description,
                    icon: item.icon,
                    rarityText: item.rarityText
                });
            }
        }
    }

    // The look's own volume level, at the window's scale: Theme.dp follows only the Universe look's root.
    Loader {
        id: osd
        objectName: "volumeOsd"

        anchors.fill: parent
        // A level says how high above its floor it rests, when not 120.
        anchors.bottomMargin: Math.max(0, ask.fromBottom + 24 * overlay.unit - (osd.item?.rest ?? 120 * overlay.unit))
        anchors.rightMargin: ask.fromRight
        source: api.theme.osd
        z: 5
        onLoaded: item.unit = Qt.binding(() => overlay.unit)
    }

    Kit.AskOverlay {
        id: ask

        anchors.fill: parent
        source: Qt.resolvedUrl(api.theme.ask)
        unit: overlay.unit
        z: 4
    }

    Rectangle {
        id: flash

        anchors.fill: parent
        color: "white"
        opacity: 0.0
        z: 10

        SequentialAnimation {
            id: flashAnim
            NumberAnimation {
                target: flash
                property: "opacity"
                to: 0.85
                duration: 40
            }
            NumberAnimation {
                target: flash
                property: "opacity"
                to: 0.0
                duration: 320
                easing.type: Easing.OutQuad
            }
        }

        Connections {
            target: api.home
            function onScreenshotGrabbed() {
                flashAnim.restart();
            }
        }
    }

    // A shot lost after its shutter, said over the game while Home holds the window up; an open dock says it in its own row.
    Item {
        objectName: "lostShot"

        readonly property real s: overlay.height > 0 ? overlay.height / 1080 : 1

        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: -ask.fromRight / 2
        anchors.top: parent.top
        anchors.topMargin: 36 * s
        width: lostPill.width
        height: lostPill.height
        visible: !api.home.open && Notices.current !== null && Notices.current.key === "shotLost"
        z: 6

        NoticePill {
            id: lostPill
            maxWidth: (overlay.width - ask.fromRight) / 2
        }

        Connections {
            target: api.home
            function onScreenshotLost() {
                if (!api.home.open)
                    Notices.fail("Screenshot not saved", "shotLost");
            }
        }
    }
}
