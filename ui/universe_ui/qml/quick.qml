import QtQuick
import QtQuick.Window

Window {
    id: win
    objectName: "quickOverlayWindow"

    visible: api.home.quickOpen
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: "transparent"
    title: "Universe quick controls"

    readonly property var look: api.theme.card || ({})
    readonly property real s: height / 300
    width: Math.min(Screen.width * 0.5, 620)
    height: 300
    x: Math.round((Screen.width - width) / 2)
    y: Math.round(Screen.height - height - 100 * s)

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

    onVisibleChanged: {
        if (visible) {
            selected = 0;
            raise();
            requestActivate();
            panel.forceActiveFocus();
        }
    }

    Rectangle {
        id: panel
        anchors.fill: parent
        radius: 24 * win.s
        color: win.look.fill || "#1b1d24"
        border.width: 1
        border.color: win.look.edge || Qt.rgba(1, 1, 1, 0.16)
        focus: true

        Keys.onPressed: function (event) {
            if (api.keys.isCancel(event) || api.keys.isMenu(event) || event.key === Qt.Key_Home) {
                api.home.closeQuickOverlayPanel();
                event.accepted = true;
            } else if (event.key === Qt.Key_Up) {
                win.selected = Math.max(0, win.selected - 1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Down) {
                win.selected = Math.min(1, win.selected + 1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Left) {
                win.adjust(-1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Right) {
                win.adjust(1);
                event.accepted = true;
            }
        }

        Column {
            id: col
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: 24 * win.s
            spacing: 16 * win.s

            Text {
                text: "Quick controls"
                color: win.look.ink || "#ffffff"
                font.pixelSize: 24 * win.s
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
                        value: win.gamePercent,
                        muted: false
                    }
                ]
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: col.width
                    height: 60 * win.s
                    radius: 14 * win.s
                    color: win.selected === index ? Qt.rgba(1, 1, 1, 0.10) : "transparent"
                    border.width: win.selected === index ? 1 : 0
                    border.color: win.look.edge || Qt.rgba(1, 1, 1, 0.18)

                    Row {
                        anchors.fill: parent
                        anchors.leftMargin: 16 * win.s
                        anchors.rightMargin: 16 * win.s
                        spacing: 12 * win.s

                        Text {
                            width: 150 * win.s
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.label
                            color: win.look.ink || "#ffffff"
                            font.pixelSize: 18 * win.s
                        }

                        Rectangle {
                            width: parent.width - 220 * win.s
                            height: 10 * win.s
                            radius: 5 * win.s
                            anchors.verticalCenter: parent.verticalCenter
                            color: Qt.rgba(1, 1, 1, 0.12)

                            Rectangle {
                                width: parent.width * Math.max(0, Math.min(100, modelData.value)) / 100
                                height: parent.height
                                radius: parent.radius
                                color: api.theme.accent || "#7fd7ff"
                            }
                        }

                        Text {
                            width: 48 * win.s
                            anchors.verticalCenter: parent.verticalCenter
                            horizontalAlignment: Text.AlignRight
                            text: modelData.muted ? "Mute" : (modelData.value + "%")
                            color: win.look.muted || "#cfcfcf"
                            font.pixelSize: 16 * win.s
                        }
                    }
                }
            }

            Text {
                text: "Left/Right: adjust · B/Home: close"
                color: win.look.muted || "#cfcfcf"
                font.pixelSize: 14 * win.s
            }
        }
    }
}
