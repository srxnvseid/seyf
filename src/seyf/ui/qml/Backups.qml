import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

Page {
    id: root
    required property var seyf
    readonly property var backups: seyf.view.backups ?? []
    title: qsTr("Backups")

    Card {
        icon: "check"
        title: qsTr("Check the newest backup")
        detail: root.seyf.view.checked ?? ""
        WorkBar { visible: root.seyf.busy === "check"; seyf: root.seyf; Layout.preferredWidth: 180 }
        Button { visible: root.seyf.busy !== "check"; text: qsTr("Check now"); enabled: !root.seyf.busy && root.backups.length > 0; onClicked: root.seyf.checkFiles() }
    }

    Group { text: qsTr("History") }
    Card { visible: root.backups.length === 0; icon: "info"; title: qsTr("No backups yet"); detail: qsTr("Go to Home and choose “Back up now”.") }
    Repeater {
        model: root.backups
        Card {
            required property var modelData
            icon: modelData.state === "complete" ? "good" : "warn"
            iconColor: Theme.level(modelData.state === "complete" ? "good" : "warn")
            title: modelData.when
            detail: modelData.contents + (modelData.state === "complete" ? "" : qsTr(". Some files are missing"))
            Caption { text: modelData.trigger; Layout.preferredWidth: 110 }
            Caption { text: modelData.size; Layout.preferredWidth: 64; horizontalAlignment: Text.AlignRight; color: Theme.text; font.features: { "tnum": 1 } }
        }
    }
}
