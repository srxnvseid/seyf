import QtQuick
import QtQuick.Controls
import "."

Row {
    id: root
    property var days: []
    signal picked(var days)
    spacing: 4
    Repeater {
        model: [qsTr("Mo"), qsTr("Tu"), qsTr("We"), qsTr("Th"), qsTr("Fr"), qsTr("Sa"), qsTr("Su")]
        Button {
            required property string modelData
            required property int index
            text: modelData
            width: 40
            leftPadding: 4
            rightPadding: 4
            checkable: true
            checked: root.days.includes(index)
            // at least one day stays on; the switch above turns the schedule off
            onClicked: {
                const next = checked ? [...root.days, index].sort() : root.days.filter(d => d !== index)
                if (next.length) root.picked(next)
                checked = Qt.binding(() => root.days.includes(index))
            }
        }
    }
}
