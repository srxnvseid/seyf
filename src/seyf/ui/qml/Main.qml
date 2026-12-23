import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

ApplicationWindow {
    id: window
    required property var seyf
    property int page: 0
    property bool addingProject: false
    readonly property bool settingUp: !seyf.hasProject || addingProject
    property bool readingTerms: false
    readonly property bool showTerms: readingTerms || !seyf.termsAccepted
    readonly property int navWidth: width < 900 ? 200 : 250

    width: 1040
    height: 720
    minimumWidth: 780
    minimumHeight: 560
    title: seyf.demo ? qsTr("Seyf (demo with made-up data)") : "Seyf"
    color: Theme.base

    onPageChanged: { message.open = false; if (page !== 2) seyf.lock() }
    onSettingUpChanged: message.open = false

    Connections {
        target: window.seyf
        function onSaid(level, text) { message.level = level; message.text = text; message.open = true; hide.restart() }
        function onUnlockedChanged() { if (window.seyf.unlocked) message.open = false }
        function onSetUp() { window.addingProject = false; window.page = 0; window.seyf.backUp() }
    }

    component NavItem: ItemDelegate {
        id: nav
        property string glyph
        property int index
        readonly property bool current: window.page === index
        Layout.fillWidth: true
        implicitHeight: 36
        leftPadding: 14
        onClicked: window.page = index
        Accessible.name: text
        Accessible.role: Accessible.PageTab
        background: Rectangle {
            radius: 4
            color: nav.down ? Theme.pressed : nav.current || nav.hovered ? Theme.hover : "transparent"
            border.width: nav.visualFocus ? 2 : 0
            border.color: Theme.text
            Rectangle {
                x: 0
                anchors.verticalCenter: parent.verticalCenter
                width: 3
                height: nav.current ? 16 : 0
                radius: 1.5
                color: Theme.accent
                Behavior on height { NumberAnimation { duration: 167; easing.type: Easing.OutCubic } }
            }
        }
        contentItem: RowLayout {
            spacing: 14
            Icon { name: nav.glyph; size: 16; Layout.preferredWidth: 16 }
            Body { text: nav.text; Layout.fillWidth: true; wrapMode: Text.NoWrap }
        }
    }

    Loader {
        anchors.fill: parent
        active: window.showTerms
        sourceComponent: Terms { seyf: window.seyf; reading: window.seyf.termsAccepted; onClosed: window.readingTerms = false }
    }

    RowLayout {
        visible: !window.showTerms
        anchors.fill: parent
        spacing: 0

        ColumnLayout {
            visible: !window.settingUp
            Layout.fillHeight: true
            Layout.preferredWidth: window.navWidth
            Layout.maximumWidth: window.navWidth
            Layout.margins: 8
            spacing: 4

            RowLayout {
                spacing: 12
                Layout.margins: 8
                Layout.bottomMargin: 14
                Image { source: "icons/app.svg"; sourceSize: Qt.size(36, 36) }
                ColumnLayout {
                    spacing: 0
                    Body { text: window.seyf.view.name ?? ""; font.weight: Font.DemiBold; elide: Text.ElideRight; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                    Caption { text: window.seyf.view.about ?? ""; Layout.fillWidth: true }
                }
            }
            ComboBox {
                id: picker
                visible: count > 1
                Layout.fillWidth: true
                Layout.bottomMargin: 8
                model: window.seyf.projects
                textRole: "name"
                valueRole: "id"
                Accessible.name: qsTr("Project")
                function follow() { currentIndex = indexOfValue(window.seyf.view.id) }
                Component.onCompleted: follow()
                onCountChanged: follow()
                Connections { target: window.seyf; function onViewChanged() { picker.follow() } }
                onActivated: window.seyf.selectProject(currentValue)
            }
            NavItem { index: 0; glyph: "home"; text: qsTr("Home") }
            NavItem { index: 1; glyph: "backups"; text: qsTr("Backups") }
            NavItem { index: 2; glyph: "restore"; text: qsTr("Restore") }
            Item { Layout.fillHeight: true }
            Button {
                visible: window.seyf.updates.announce
                text: qsTr("Version %1 is ready").arg(window.seyf.updates.newest)
                Layout.fillWidth: true
                Layout.bottomMargin: 6
                onClicked: window.page = 3
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.line; Layout.bottomMargin: 4 }
            NavItem { index: 3; glyph: "settings"; text: qsTr("Settings") }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            InfoBar {
                id: message
                visible: open
                onClosed: open = false
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Layout.topMargin: 12
                Layout.maximumWidth: 1000
                Timer { id: hide; interval: message.level === "good" ? 9000 : 20000; onTriggered: message.open = false }
            }
            StackLayout {
                visible: !window.settingUp
                currentIndex: window.page
                Home { seyf: window.seyf; onOpenSettings: window.page = 3 }
                Backups { seyf: window.seyf }
                Restore { seyf: window.seyf }
                Settings { seyf: window.seyf; onAddProject: window.addingProject = true; onReadTerms: window.readingTerms = true }
            }
            Loader {
                active: window.settingUp
                visible: active
                Layout.fillWidth: true
                Layout.fillHeight: true
                sourceComponent: Setup { seyf: window.seyf; canCancel: window.seyf.hasProject; onCancelled: window.addingProject = false }
            }
        }
    }

    Repeater {
        model: 4
        Item { required property int index; Shortcut { sequence: "Ctrl+" + (index + 1); enabled: !window.settingUp && !window.showTerms; onActivated: window.page = index } }
    }
}
