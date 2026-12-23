import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// Terms of use and privacy. Shown before anything else until they are accepted, and from Settings.
ColumnLayout {
    id: root
    required property var seyf
    property bool reading: false  // opened from Settings, so there is nothing to accept
    property string language: Qt.locale().name.startsWith("az") ? "az" : "en"
    readonly property var words: language === "az"
        ? { agree: "Şərtləri oxudum və qəbul edirəm", accept: "Qəbul edirəm", leave: "Seyf-i bağla", back: "Geri" }
        : { agree: "I have read the terms and agree to them", accept: "Accept", leave: "Close Seyf", back: "Back" }
    signal closed()
    spacing: 0

    Page {
        id: page
        columnWidth: 720
        Layout.fillWidth: true
        Layout.fillHeight: true

        RowLayout {
            spacing: 8
            Layout.bottomMargin: 8
            Image { source: "icons/app.svg"; sourceSize: Qt.size(28, 28); Layout.rightMargin: 4 }
            Repeater {
                model: [{ key: "az", text: "Azərbaycanca" }, { key: "en", text: "English" }]
                Button {
                    required property var modelData
                    text: modelData.text
                    checkable: true
                    autoExclusive: true
                    checked: root.language === modelData.key
                    onClicked: { root.language = modelData.key; page.contentItem.contentY = 0 }
                }
            }
        }
        Repeater {
            model: root.seyf.terms(root.language)  // one entry per paragraph, list or heading
            Body {
                required property string modelData
                readonly property bool heading: modelData.startsWith("#")
                Layout.fillWidth: true
                Layout.topMargin: modelData.startsWith("## ") ? 16 : 0
                Layout.bottomMargin: 4
                textFormat: heading ? Text.PlainText : Text.MarkdownText
                text: heading ? modelData.replace(/^#+ /, "") : modelData
                font.pixelSize: modelData.startsWith("## ") ? 18 : heading ? 28 : 14
                font.weight: heading ? Font.DemiBold : Font.Normal
                Accessible.role: heading ? Accessible.Heading : Accessible.StaticText
            }
        }
    }

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.line }
    RowLayout {
        Layout.fillWidth: true
        Layout.margins: 16
        Layout.leftMargin: 32
        Layout.rightMargin: 32
        spacing: 8
        CheckBox { id: agree; visible: !root.reading; text: root.words.agree; leftPadding: 0 }
        Item { Layout.fillWidth: true }
        Button { visible: root.reading; text: root.words.back; onClicked: root.closed() }
        Button { visible: !root.reading; text: root.words.leave; onClicked: Qt.quit() }
        Button { visible: !root.reading; text: root.words.accept; highlighted: true; enabled: agree.checked; onClicked: Qt.callLater(root.seyf.acceptTerms) }
    }
}
