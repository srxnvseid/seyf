import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// Four weeks of planned days. Shape and colour both carry the meaning.
ColumnLayout {
    id: root
    property var days: []
    spacing: 14

    GridLayout {
        columns: 7
        columnSpacing: 6
        rowSpacing: 6
        Repeater {
            model: [qsTr("Mo"), qsTr("Tu"), qsTr("We"), qsTr("Th"), qsTr("Fr"), qsTr("Sa"), qsTr("Su")]
            Caption {
                required property string modelData
                text: modelData
                Layout.preferredWidth: 30
                horizontalAlignment: Text.AlignHCenter
            }
        }
        Repeater {
            model: root.days
            Rectangle {
                id: cell
                required property var modelData
                readonly property string mark: modelData.mark
                Layout.preferredWidth: 30
                Layout.preferredHeight: 30
                radius: 4
                color: mark === "made" ? Theme.good : hover.hovered ? Theme.hover : "transparent"
                border.width: mark === "made" || mark === "none" && !modelData.today ? 0 : modelData.today ? 2 : 1
                border.color: mark === "missed" ? Theme.bad : modelData.today ? Theme.accent : Theme.line
                Accessible.role: Accessible.StaticText
                Accessible.name: modelData.label

                Icon { anchors.centerIn: parent; visible: cell.mark === "made"; name: "good"; size: 14; color: Theme.levelText }
                Icon { anchors.centerIn: parent; visible: cell.mark === "missed"; name: "close"; size: 11; color: Theme.bad }
                Rectangle { anchors.centerIn: parent; visible: cell.mark === "covered"; width: 8; height: 8; radius: 4; color: Theme.good }
                Rectangle { anchors.centerIn: parent; visible: cell.mark === "none" || cell.mark === "planned"; width: 4; height: 4; radius: 2; color: cell.mark === "planned" ? Theme.muted : Theme.line }

                HoverHandler { id: hover }
                ToolTip.visible: hover.hovered
                ToolTip.delay: 250
                ToolTip.text: modelData.label
            }
        }
    }
    Row {
        spacing: 16
        Row { spacing: 6; Rectangle { width: 12; height: 12; radius: 2; color: Theme.good; anchors.verticalCenter: parent.verticalCenter } Caption { text: qsTr("Made") } }
        Row { spacing: 6; Rectangle { width: 8; height: 8; radius: 4; color: Theme.good; anchors.verticalCenter: parent.verticalCenter } Caption { text: qsTr("Made later") } }
        Row { spacing: 6; Icon { name: "close"; size: 10; color: Theme.bad; anchors.verticalCenter: parent.verticalCenter } Caption { text: qsTr("Missed") } }
    }
}
