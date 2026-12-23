import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

Rectangle {
    id: root
    property bool open: false
    property string level: "good"
    property string text
    signal closed()
    implicitHeight: row.implicitHeight + 20
    radius: 4
    color: Theme.levelBack(level)
    border.color: Theme.cardLine
    Accessible.role: Accessible.AlertMessage
    Accessible.name: text

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 6
        spacing: 12
        Badge { level: root.level; size: 16 }
        Body { text: root.text; wrapMode: Text.Wrap; Layout.fillWidth: true }
        ToolButton {
            contentItem: Icon { name: "close"; size: 12 }
            implicitWidth: 36; implicitHeight: 32
            Accessible.name: qsTr("Close")
            onClicked: root.closed()
        }
    }
}
