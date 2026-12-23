import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

Page {
    id: root
    required property var seyf
    property string folder: ""
    readonly property bool ready: !seyf.busy && which.count > 0
    title: qsTr("Restore")
    corner: Button { visible: root.seyf.unlocked; text: qsTr("Lock"); enabled: !root.seyf.busy; onClicked: root.seyf.lock() }

    Body {
        Layout.fillWidth: true
        Layout.bottomMargin: 12
        color: Theme.muted
        text: root.seyf.unlocked
            ? qsTr("The vault is open. It locks again when you leave this page, or after 10 minutes.")
            : qsTr("Backups can only be opened with your passphrase or your recovery key. Neither is stored on this PC.")
    }

    Rectangle {
        visible: !root.seyf.unlocked
        Layout.fillWidth: true
        implicitHeight: door.implicitHeight + 40
        radius: 4
        color: Theme.card
        border.color: Theme.cardLine
        ColumnLayout {
            id: door
            x: 20
            y: 20
            width: Math.min(parent.width - 40, 480)
            spacing: 16
            Field { id: secret; label: qsTr("Passphrase or recovery key"); secret: true; onAccepted: if (unlock.enabled) unlock.clicked() }
            Button {
                id: unlock
                text: root.seyf.busy === "unlock" ? qsTr("Unlocking") : qsTr("Unlock")
                highlighted: true
                enabled: secret.text.length > 0 && !root.seyf.busy
                onClicked: { root.seyf.unlock(root.folder, secret.text); secret.text = "" }
            }
        }
    }
    Card {
        visible: !root.seyf.unlocked
        icon: "folder"
        path: root.folder !== ""
        title: qsTr("Backup folder from another PC")
        detail: root.folder ? root.seyf.localPath(root.folder) : qsTr("Connect the drive, or download the folder from your cloud copy, then choose it here.")
        Button { visible: root.folder !== ""; text: qsTr("Use this PC"); onClicked: root.folder = "" }
        Button { text: qsTr("Choose folder"); onClicked: pickVault.open() }
    }

    ColumnLayout {
        visible: root.seyf.unlocked
        spacing: 4
        Layout.fillWidth: true

        Card {
            icon: "clock"
            title: qsTr("Backup")
            detail: which.currentIndex >= 0 ? root.seyf.openBackups[which.currentIndex]?.contents ?? "" : ""
            ComboBox { id: which; Layout.preferredWidth: 220; model: root.seyf.openBackups; textRole: "when"; valueRole: "name"; Accessible.name: qsTr("Backup") }
        }
        Card {
            icon: "check"
            title: qsTr("Test it")
            detail: qsTr("Opens every file and reads the database copy to the end. Nothing is written to the disk and your project is not touched.")
            Button { text: qsTr("Test"); enabled: root.ready; onClicked: root.seyf.openEverything(which.currentValue) }
        }
        Card {
            icon: "unlock"
            title: qsTr("Take the data out")
            detail: qsTr("Writes a normal, unencrypted copy with instructions for loading it into a new Supabase project. Anyone who opens that folder can read your users’ data, so delete it afterwards.")
            Button { text: qsTr("Choose where"); enabled: root.ready; onClicked: pickTarget.open() }
        }
        WorkBar { visible: ["open", "export"].includes(root.seyf.busy); seyf: root.seyf; Layout.topMargin: 10; Layout.bottomMargin: 6 }

        Expander {
            visible: !root.seyf.demo
            icon: "search"
            title: qsTr("Find one person")
            detail: qsTr("Collects one user’s account, rows and files, for a data request or an account deleted by mistake.")
            RowLayout {
                spacing: 8
                Field { id: who; label: qsTr("Email, phone number or user ID"); onAccepted: if (search.enabled) search.clicked() }
                Button {
                    id: search
                    text: root.seyf.busy === "person" ? qsTr("Searching") : qsTr("Find")
                    enabled: who.text.trim() !== "" && root.ready
                    Layout.alignment: Qt.AlignBottom
                    onClicked: root.seyf.findPerson(which.currentValue, who.text)
                }
            }
            Body { visible: text; text: root.seyf.person; Layout.fillWidth: true }
            Button { visible: root.seyf.person !== ""; text: qsTr("Save unencrypted copy"); enabled: !root.seyf.busy; onClicked: pickPerson.open() }
        }
    }

    FolderDialog { id: pickVault; title: qsTr("Choose a Seyf backup folder"); onAccepted: root.folder = selectedFolder }
    FolderDialog { id: pickTarget; title: qsTr("Where should the unencrypted copy go?"); onAccepted: root.seyf.exportTo(which.currentValue, selectedFolder) }
    FolderDialog { id: pickPerson; title: qsTr("Where should this person’s data go?"); onAccepted: root.seyf.savePerson(selectedFolder) }
}
