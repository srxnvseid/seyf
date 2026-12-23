import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// A labelled drop-down list. `choices` is a list of { key, text }.
ColumnLayout {
    id: root
    property string label
    property string help
    property var choices: []
    property alias key: box.currentValue
    property string kept  // what was chosen, also after the list itself changed
    signal picked()
    spacing: 6
    Layout.fillWidth: true

    function choose(key) { kept = key; box.currentIndex = Math.max(0, choices.findIndex(c => c.key === key)) }

    Body { text: root.label; visible: root.label }
    ComboBox {
        id: box
        Layout.preferredWidth: 340
        model: root.choices
        textRole: "text"
        valueRole: "key"
        Accessible.name: root.label
        onModelChanged: if (root.kept) root.choose(root.kept)
        onActivated: { root.kept = currentValue; root.picked() }
    }
    Caption { visible: root.help; text: root.help; Layout.fillWidth: true }
}
