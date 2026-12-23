import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// Scrolling page with a title and one readable column, as in Windows Settings.
ScrollView {
    id: root
    property string title
    property int columnWidth: 1000
    property alias corner: corner.data  // sits on the right of the title
    default property alias content: column.data
    contentWidth: availableWidth
    clip: true

    Item {
        width: root.availableWidth
        implicitHeight: column.implicitHeight + 60
        ColumnLayout {
            id: column
            x: 32
            y: 24
            width: Math.min(root.columnWidth, parent.width - 64)
            spacing: 4
            RowLayout {
                visible: root.title
                Layout.bottomMargin: 10
                Title { text: root.title; Layout.fillWidth: true }
                Row { id: corner; spacing: 8 }
            }
        }
    }
}
