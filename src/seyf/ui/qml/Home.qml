import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

Page {
    id: root
    required property var seyf
    signal openSettings()
    readonly property var view: seyf.view
    readonly property string level: view.status?.level ?? "warn"
    readonly property bool working: seyf.busy === "backup"

    RowLayout {
        spacing: 18
        Layout.fillWidth: true
        Layout.bottomMargin: 6
        Item {
            implicitWidth: 52
            implicitHeight: 52
            Layout.alignment: Qt.AlignTop
            Badge { visible: !root.working; anchors.centerIn: parent; level: root.level; size: 48 }
            BusyIndicator { visible: root.working; running: visible; anchors.fill: parent }
        }
        ColumnLayout {
            spacing: 4
            Title { text: root.working ? qsTr("Making a backup") : root.view.status?.title ?? ""; Layout.fillWidth: true }
            Body { visible: !root.working; text: root.view.status?.detail ?? ""; color: Theme.muted; Layout.fillWidth: true }
            WorkBar { visible: root.working; seyf: root.seyf; Layout.topMargin: 6 }
        }
        Button {
            text: qsTr("Back up now")
            highlighted: true
            enabled: !root.seyf.busy
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 8
            onClicked: root.seyf.backUp()
        }
    }

    ColumnLayout {
        id: details
        readonly property var lines: [...(root.view.problems ?? []), ...(root.view.losses ?? [])]
        visible: lines.length > 0 && !root.working
        spacing: 6
        Layout.fillWidth: true
        Layout.leftMargin: 70
        Repeater {
            model: details.lines
            Body { required property string modelData; text: modelData; Layout.fillWidth: true }
        }
        Button { visible: (root.view.losses?.length ?? 0) > 0; text: qsTr("This was intended"); enabled: !root.seyf.busy; Layout.topMargin: 4; onClicked: root.seyf.acceptLosses() }
    }

    GridLayout {
        columns: root.width > 640 ? 2 : 1
        columnSpacing: 32
        rowSpacing: 0
        Layout.fillWidth: true

        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: false
            spacing: 4
            Group { text: qsTr("Last four weeks") }
            Rectangle {
                implicitWidth: weeks.implicitWidth + 36
                implicitHeight: weeks.implicitHeight + 32
                radius: 4
                color: Theme.card
                border.color: Theme.cardLine
                Weeks { id: weeks; x: 18; y: 16; days: root.view.days ?? [] }
            }
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            spacing: 4
            Group { text: qsTr("In the newest backup") }
            Card { visible: !(root.view.covered?.length); icon: "info"; title: qsTr("Nothing yet"); detail: qsTr("Your tables, rows and files are listed here after the first backup.") }
            Repeater {
                model: root.view.covered
                Card { required property var modelData; icon: modelData.icon; title: modelData.name; detail: modelData.value }
            }
        }
    }

    Group { text: qsTr("Where it is kept") }
    Repeater {
        model: root.view.places
        Card {
            id: place
            required property var modelData
            icon: modelData.icon
            iconColor: modelData.set ? Theme.text : Theme.warn
            title: modelData.name
            detail: modelData.value
            path: modelData.icon === "folder"
            Button {
                visible: place.modelData.icon === "folder" || !place.modelData.set
                text: place.modelData.icon === "folder" ? qsTr("Open folder") : qsTr("Set up")
                onClicked: place.modelData.icon === "folder" ? root.seyf.showFolder(root.view.settings.vault_path) : root.openSettings()
            }
        }
    }

    Group { text: qsTr("Help") }
    Card {
        icon: "info"
        title: qsTr("Report a problem")
        detail: qsTr("Opens GitHub Issues in your browser. Everyone can read them, so leave out keys, addresses and real data.")
        Button { text: qsTr("Report"); Accessible.name: qsTr("Report a problem on GitHub"); onClicked: Qt.openUrlExternally("https://github.com/srxnvseid/seyf/issues") }
    }
}
