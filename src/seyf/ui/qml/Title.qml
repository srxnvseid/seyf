import QtQuick
import QtQuick.Controls
import "."

Label {
    color: Theme.text
    font.family: Theme.display
    font.pixelSize: 28
    font.weight: Font.DemiBold
    wrapMode: Text.WordWrap
    Accessible.role: Accessible.Heading
}
