import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// A card that opens to show more.
Rectangle {
    id: root
    property alias icon: head.icon
    property alias title: head.title
    property alias detail: head.detail
    property bool open: false
    default property alias content: body.data
    Layout.fillWidth: true
    implicitHeight: head.implicitHeight + (open ? body.implicitHeight + 40 : 0)
    radius: 4
    color: Theme.card
    border.color: Theme.cardLine
    clip: true
    Behavior on implicitHeight { NumberAnimation { duration: 167; easing.type: Easing.OutCubic } }

    Card {
        id: head
        width: parent.width
        height: implicitHeight
        color: tap.pressed ? Theme.pressed : hover.hovered ? Theme.hover : "transparent"
        border.color: activeFocus ? Theme.accent : "transparent"
        border.width: activeFocus ? 2 : 1
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: title
        Accessible.description: detail
        Accessible.onPressAction: root.open = !root.open
        Keys.onSpacePressed: root.open = !root.open
        Keys.onReturnPressed: root.open = !root.open
        Icon {
            name: "down"; size: 12
            rotation: root.open ? 180 : 0
            Behavior on rotation { NumberAnimation { duration: 167; easing.type: Easing.OutCubic } }
        }
    }
    Item {  // over the whole row: handlers written inside Card would only cover its right end
        width: head.width
        height: head.height
        HoverHandler { id: hover }
        TapHandler { id: tap; onTapped: root.open = !root.open }
    }
    Rectangle { y: head.height; width: parent.width; height: 1; color: Theme.cardLine; visible: root.open }
    ColumnLayout {
        id: body
        visible: root.implicitHeight > head.implicitHeight + 1
        x: 56
        y: head.height + 20
        width: parent.width - 56 - 16
        spacing: 14
    }
}
