import QtQuick
import "."

// A glyph from the icon font that Windows itself uses.
Text {
    property string name
    property int size: 20
    readonly property var glyphs: ({
        home: "\uE80F", backups: "\uE81C", restore: "\uE777", settings: "\uE713", database: "\uE80A", users: "\uE716",
        file: "\uE8A5", folder: "\uE8B7", cloud: "\uE753", good: "\uE73E", warn: "\uE814", bad: "\uE711", lock: "\uE72E",
        unlock: "\uE785", add: "\uE710", calendar: "\uE787", clock: "\uE823", sync: "\uE895", search: "\uE721", save: "\uE74E",
        tools: "\uE90F", log: "\uE9F9", check: "\uE9D5", down: "\uE70D", close: "\uE711", eye: "\uE7B3", photo: "\uE91B",
        info: "\uE946", link: "\uE8A7", copy: "\uE8C8", key: "\uE8D7", keep: "\uE74D", update: "\uE896", person: "\uE77B"
    })
    text: glyphs[name] ?? ""
    font.family: Qt.fontFamilies().includes("Segoe Fluent Icons") ? "Segoe Fluent Icons" : "Segoe MDL2 Assets"
    font.pixelSize: size
    color: Theme.text
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    Accessible.ignored: true
}
