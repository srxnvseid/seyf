import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// A labelled text field with an optional line of help below it.
ColumnLayout {
    id: root
    property string label
    property string help
    property alias text: input.text
    property alias placeholder: input.placeholderText
    property bool secret: false
    signal accepted()
    spacing: 6
    Layout.fillWidth: true

    Body { text: root.label; visible: root.label }
    RowLayout {
        spacing: 4
        TextField {
            id: input
            Layout.fillWidth: true
            echoMode: root.secret && !reveal.checked ? TextInput.Password : TextInput.Normal
            inputMethodHints: root.secret ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText : Qt.ImhNone
            Accessible.name: root.label
            onAccepted: root.accepted()
        }
        ToolButton {
            id: reveal
            visible: root.secret
            checkable: true
            implicitWidth: 36
            implicitHeight: 32
            contentItem: Icon { name: "eye"; size: 14 }
            Accessible.name: qsTr("Show %1").arg(root.label)
            ToolTip.visible: hovered
            ToolTip.delay: 500
            ToolTip.text: checked ? qsTr("Hide") : qsTr("Show")
        }
    }
    Caption { visible: root.help; text: root.help; Layout.fillWidth: true }
}
