import QtQuick
import "../core"

// The home's backdrop: the focused tile's world at full bleed, cross-faded once the incoming picture is decoded.
// `target`: { source, cropped } for a game's art, { scene: "welcome" | "system" } for the console's own.
Item {
    id: root

    property var target: ({
            scene: "system"
        })
    property int duration: Theme.durBackdrop
    // Past the hero, the world goes dark under the hub's strips.
    property real dim: 0
    property bool shaded: true
    // Held still while a game covers it.
    readonly property bool live: visible && !Theme.covered

    // The world drifts and zooms slowly behind the tiles, as the Universe look's backdrop does.
    readonly property real zoomLow: 1.04
    readonly property real zoomHigh: 1.11
    readonly property real driftRangeX: Math.min(Theme.dp(24), Math.max(0, (zoomLow - 1) * width / 2))
    readonly property real driftRangeY: Math.min(Theme.dp(12), Math.max(0, (zoomLow - 1) * height / 2))

    property bool showA: true

    function keyOf(t) {
        return t ? (t.scene || "") + "|" + String(t.source || "") : "";
    }

    onTargetChanged: {
        var incoming = showA ? b : a;
        var shown = showA ? a : b;
        if (keyOf(shown.spec) === keyOf(target))
            return;
        incoming.spec = target;
        commit();
    }

    function commit() {
        var incoming = showA ? b : a;
        if (keyOf(incoming.spec) === keyOf(target) && incoming.ready)
            showA = !showA;
    }

    component Layer: Item {
        id: slide

        property var spec: ({
                scene: ""
            })
        readonly property string scene: spec && spec.scene ? spec.scene : ""
        readonly property url source: spec && !spec.scene && spec.source ? spec.source : ""
        readonly property bool ready: scene !== "" || String(source) === "" || picture.status === Image.Ready || picture.status === Image.Error
        readonly property bool moving: root.live && visible && scene === "" && String(source) !== "" && (picture.status === Image.Ready || picture.status === Image.Error)

        anchors.fill: parent
        visible: opacity > 0.001
        clip: true
        onReadyChanged: if (ready)
            root.commit()

        Behavior on opacity {
            NumberAnimation {
                duration: root.duration
                easing.type: Easing.InOutQuad
            }
        }

        Backdrop {
            anchors.fill: parent
            visible: slide.scene === "system" || (slide.scene === "" && (String(slide.source) === "" || picture.status === Image.Error))
        }

        Loader {
            anchors.fill: parent
            active: slide.scene === "welcome"
            sourceComponent: WelcomeScene {
                running: root.live && slide.opacity > 0.5
            }
        }

        Item {
            id: motion
            objectName: "backdropMotion"
            anchors.fill: parent
            scale: root.zoomLow
            transform: Translate {
                id: drift
                x: root.live ? -root.driftRangeX : 0
                y: root.live ? -root.driftRangeY : 0
            }

            Image {
                id: picture
                anchors.fill: parent
                source: slide.source
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                smooth: true
                cache: true
                sourceSize.width: 1920
                visible: slide.scene === "" && status === Image.Ready
            }
        }

        // Three loops on periods that never line up, paused off screen or behind a game, as the Universe look's backdrop.
        SequentialAnimation {
            running: slide.moving
            paused: slide.moving && (!slide.visible || Theme.covered)
            loops: Animation.Infinite

            NumberAnimation {
                target: motion
                property: "scale"
                from: root.zoomLow
                to: root.zoomHigh
                duration: Theme.durWorldZoom
                easing.type: Easing.InOutQuad
            }
            NumberAnimation {
                target: motion
                property: "scale"
                from: root.zoomHigh
                to: root.zoomLow
                duration: Theme.durWorldZoom
                easing.type: Easing.InOutQuad
            }
        }

        SequentialAnimation {
            running: slide.moving
            paused: slide.moving && (!slide.visible || Theme.covered)
            loops: Animation.Infinite

            NumberAnimation {
                target: drift
                property: "x"
                from: -root.driftRangeX
                to: root.driftRangeX
                duration: Theme.durWorldDriftX
                easing.type: Easing.InOutQuad
            }
            NumberAnimation {
                target: drift
                property: "x"
                from: root.driftRangeX
                to: -root.driftRangeX
                duration: Theme.durWorldDriftX
                easing.type: Easing.InOutQuad
            }
        }

        SequentialAnimation {
            running: slide.moving
            paused: slide.moving && (!slide.visible || Theme.covered)
            loops: Animation.Infinite

            NumberAnimation {
                target: drift
                property: "y"
                from: -root.driftRangeY
                to: root.driftRangeY
                duration: Theme.durWorldDriftY
                easing.type: Easing.InOutQuad
            }
            NumberAnimation {
                target: drift
                property: "y"
                from: root.driftRangeY
                to: -root.driftRangeY
                duration: Theme.durWorldDriftY
                easing.type: Easing.InOutQuad
            }
        }

        Rectangle {
            anchors.fill: parent
            visible: slide.spec && slide.spec.cropped === true
            color: Qt.rgba(0.03, 0.035, 0.05, 0.5)
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.ground
    }

    Layer {
        id: a
        opacity: root.showA ? 1.0 : 0.0
    }

    Layer {
        id: b
        opacity: root.showA ? 0.0 : 1.0
    }

    Item {
        anchors.fill: parent
        visible: root.shaded

        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(0, 0, 0, 0.14)
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            height: parent.height * 0.36
            gradient: Gradient {
                GradientStop {
                    position: 0.0
                    color: Qt.rgba(0, 0, 0, 0.55)
                }
                GradientStop {
                    position: 1.0
                    color: Qt.rgba(0, 0, 0, 0)
                }
            }
        }

        Rectangle {
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: parent.width * 0.6
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop {
                    position: 0.0
                    color: Qt.rgba(0, 0, 0, 0.5)
                }
                GradientStop {
                    position: 1.0
                    color: Qt.rgba(0, 0, 0, 0)
                }
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: parent.height * 0.42
            gradient: Gradient {
                GradientStop {
                    position: 0.0
                    color: Qt.rgba(0, 0, 0, 0)
                }
                GradientStop {
                    position: 1.0
                    color: Qt.rgba(0, 0, 0, 0.72)
                }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        color: "#05060a"
        opacity: root.dim
    }
}
