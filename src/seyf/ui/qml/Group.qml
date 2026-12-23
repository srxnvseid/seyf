import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// The bold line above a group of cards.
Label {
    color: Theme.text
    font.pixelSize: 14
    font.weight: Font.DemiBold
    Layout.fillWidth: true
    Layout.topMargin: 22
    Layout.bottomMargin: 4
    Accessible.role: Accessible.Heading
}
