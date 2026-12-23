import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

ColumnLayout {
    id: root
    required property var seyf
    spacing: 8
    Layout.fillWidth: true

    ProgressBar {
        id: bar
        Layout.fillWidth: true
        indeterminate: root.seyf.of === 0
        to: Math.max(1, root.seyf.of)
        value: root.seyf.at
        background: Item {
            implicitHeight: 3
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 1; color: Theme.muted }
        }
        contentItem: Item {
            implicitHeight: 3
            clip: true
            Rectangle {
                id: fill
                height: 3
                radius: 1.5
                color: Theme.accent
                width: bar.indeterminate ? parent.width * 0.3 : parent.width * bar.visualPosition
                NumberAnimation on x {
                    running: bar.indeterminate && bar.visible
                    loops: Animation.Infinite
                    from: -bar.width * 0.3
                    to: bar.width
                    duration: 1600
                    easing.type: Easing.InOutQuad
                    onStopped: fill.x = 0
                }
            }
        }
    }
    Caption {
        Layout.fillWidth: true
        font.features: { "tnum": 1 }
        text: root.seyf.of > 0 ? qsTr("%1: %2 of %3").arg(root.seyf.step).arg(root.seyf.at).arg(root.seyf.of)
            : root.seyf.at > 0 ? qsTr("%1: %2 so far").arg(root.seyf.step).arg(root.seyf.at)
            : root.seyf.step || qsTr("Starting")
    }
}
