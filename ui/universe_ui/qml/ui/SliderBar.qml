import QtQuick

// A draggable 0–100 % volume bar: its knob follows the finger or pointer and snaps to `step` percents.
Item {
    id: root
    objectName: "volumeSlider"

    property string soundKey: ""
    property real value: 0
    property real step: 5
    property color fillColor: "#ffffff"
    property color trackColor: "#44ffffff"
    property color knobColor: "#ffffff"
    property color textColor: "#ffffff"
    property string fontFamily: "sans-serif"
    property real fontSize: 20
    property int fontWeight: Font.Normal
    property real barHeight: 8
    property bool focused: false
    readonly property real fraction: Math.max(0, Math.min(1, value / 100))
    readonly property real barWidth: Math.max(0, width - label.width - labelGap)
    readonly property real labelGap: label.visible ? Math.round(fontSize * 0.8) : 0

    signal grabbed

    width: 260
    height: 44

    function applyX(x) {
        var fraction = Math.max(0, Math.min(1, x / Math.max(1, barWidth)));
        var next = Math.round(fraction * 100 / step) * step;
        next = Math.max(0, Math.min(100, next));
        if (soundKey !== "" && typeof api !== "undefined" && api.sound)
            api.sound.setVolume(soundKey, next);
    }

    Rectangle {
        id: track
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        width: root.barWidth
        height: root.barHeight
        radius: height / 2
        color: root.trackColor

        Rectangle {
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: parent.width * root.fraction
            radius: height / 2
            color: root.fillColor
        }
    }

    Rectangle {
        id: knob
        x: track.x + Math.max(0, Math.min(track.width - width, track.width * root.fraction - width / 2))
        anchors.verticalCenter: track.verticalCenter
        width: root.focused ? Math.round(root.fontSize * 1.15) : Math.round(root.fontSize)
        height: width
        radius: width / 2
        color: root.knobColor
        border.width: Math.max(1, Math.round(root.barHeight / 4))
        border.color: root.trackColor
    }

    Text {
        id: label
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: Math.round(root.value) + "%"
        color: root.textColor
        font.family: root.fontFamily
        font.pixelSize: root.fontSize
        font.weight: root.fontWeight
        horizontalAlignment: Text.AlignRight
        width: Math.max(implicitWidth, root.fontSize * 2)
    }

    DragHandler {
        id: drag

        readonly property real along: centroid.scenePosition.x - root.mapToItem(null, 0, 0).x

        target: null
        acceptedDevices: PointerDevice.TouchScreen | PointerDevice.Mouse
        acceptedButtons: Qt.LeftButton
        dragThreshold: 0
        xAxis.enabled: true
        yAxis.enabled: false
        grabPermissions: PointerHandler.CanTakeOverFromItems | PointerHandler.CanTakeOverFromHandlersOfDifferentType
        onActiveChanged: {
            if (active) {
                root.grabbed();
                root.applyX(along);
            }
        }
        onAlongChanged: if (active)
            root.applyX(along)
    }
}
