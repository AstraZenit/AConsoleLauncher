import QtQuick
import "../core"
import "../ui"
import "../../kit" as Kit

Kit.FormPage {
    id: page

    list: view.list
    rows: view.rows
    readonly property bool acts: zone !== "rows" || view.rows.acts

    function toList() {
        view.back();
    }

    Column {
        x: Theme.dp(96)
        y: Theme.dp(72)
        width: Theme.dp(420)
        spacing: Theme.dp(8)

        Label {
            width: parent.width
            text: api.language.tr((page.info.name || ""), api.language.revision)
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            font.pixelSize: Theme.sp(Theme.fontRow)
        }

        Label {
            width: parent.width
            visible: text !== ""
            text: api.language.tr(([page.info.meta || "", page.info.warning || ""].filter(t => t !== "").join("\n")), api.language.revision)
            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
            maximumLineCount: 6
            color: Theme.textSecondary
            font.pixelSize: Theme.sp(Theme.fontSmall)
        }

        Label {
            width: parent.width
            visible: text !== ""
            text: api.language.tr((page.info.description || ""), api.language.revision)
            wrapMode: Text.WordWrap
            maximumLineCount: 4
            color: Theme.textSecondary
            font.pixelSize: Theme.sp(Theme.fontSmall)
        }
    }

    FormView {
        id: view

        form: page
        icon: page.runner ? "chip" : page.source ? "cloud" : "puzzle"
    }

    LoginCard {
        x: page.width - Theme.dp(480)
        y: Theme.dp(300)
        width: Theme.dp(400)
        source: page.source ? page.args.source : ""
        link: page.addon && page.info.name !== undefined ? {
            url: page.info.link || "",
            picture: page.info.picture || ""
        } : null
    }
}
