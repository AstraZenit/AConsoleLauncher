import QtQuick
import "../core"

Column {
    id: caption

    property string title: ""
    property string detail: ""

    x: Theme.dp(96)
    y: Theme.dp(72)
    width: Theme.dp(430)
    spacing: Theme.dp(8)

    Label {
        width: parent.width
        visible: text !== ""
        text: api.language.tr((caption.title), api.language.revision)
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        font.pixelSize: Theme.sp(Theme.fontRow)
    }

    Label {
        width: parent.width
        visible: text !== ""
        text: api.language.tr((caption.detail), api.language.revision)
        wrapMode: Text.WordWrap
        maximumLineCount: 3
        color: Theme.textSecondary
        font.pixelSize: Theme.sp(Theme.fontSmall)
    }
}
