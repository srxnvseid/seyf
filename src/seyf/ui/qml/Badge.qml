import QtQuick
import "."

// The round good, warning or problem mark.
Rectangle {
    id: root
    property string level: "good"
    property int size: 48
    implicitWidth: size
    implicitHeight: size
    radius: size / 2
    color: Theme.level(level)
    Icon {
        anchors.centerIn: parent
        name: root.level === "warn" ? "" : root.level
        text: root.level === "warn" ? "!" : glyphs[root.level]
        font.family: root.level === "warn" ? "Segoe UI Variable Display" : "Segoe Fluent Icons"
        font.weight: root.level === "warn" ? Font.Bold : Font.Normal
        size: Math.round(root.size * (root.level === "warn" ? 0.62 : 0.5))
        color: Theme.levelText
    }
}
