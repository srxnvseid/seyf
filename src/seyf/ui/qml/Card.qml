import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// One row as in Windows Settings: icon, name, explanation, and the control on the right.
Rectangle {
    id: root
    property string icon
    property color iconColor: Theme.text
    property string title
    property string detail
    property bool path: false  // the detail is a folder: one line, shortened in the middle
    default property alias content: slot.data
    Layout.fillWidth: true
    implicitHeight: Math.max(68, row.implicitHeight + 26)
    radius: 4
    color: Theme.card
    border.color: Theme.cardLine
    opacity: enabled ? 1 : 0.5

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: 18
        anchors.rightMargin: 16
        spacing: 18
        Icon { name: root.icon; color: root.iconColor; visible: root.icon; Layout.preferredWidth: 20 }
        ColumnLayout {
            spacing: 2
            Body { text: root.title; Layout.fillWidth: true }
            Caption {
                id: detail
                visible: root.detail
                text: root.detail
                Layout.fillWidth: true
                wrapMode: root.path ? Text.NoWrap : Text.Wrap
                elide: root.path ? Text.ElideMiddle : Text.ElideNone
                HoverHandler { id: hover; enabled: detail.truncated }
                ToolTip.visible: hover.hovered
                ToolTip.text: root.detail
            }
        }
        RowLayout { id: slot; spacing: 8; Layout.fillWidth: false; Layout.alignment: Qt.AlignVCenter | Qt.AlignRight }
    }
}
