import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

ColumnLayout {
    id: root
    required property var seyf
    property bool canCancel: false
    property int step: 0
    property bool connected: false
    property string testText: ""
    property bool testFailed: false
    property string recoveryKey: ""
    property var imported: ({})  // cloud copy and tools found in a .env file
    property var plan: ({ scheduled: true, days: [1, 3, 5], at: "02:00", keep_days: 30 })
    signal cancelled()
    spacing: 0

    readonly property var titles: [qsTr("Connect your database"), qsTr("Choose where backups are kept"), qsTr("Lock them with a passphrase"),
                                   qsTr("Save your recovery key"), qsTr("Set the schedule")]
    readonly property bool ready: [
        connected,
        place.text.trim() !== "",
        pass.text.length >= 12 && pass.text === again.text,
        kept.checked,
        true
    ][step]

    function form() {
        return Object.assign({ kind: kind.key }, imported, plan, database.value(), files.value(), {
                 name: name.text || qsTr("My database"), vault_path: place.text, passphrase: pass.text })
    }
    function fill(found) {
        if (found.kind) { kind.choose(found.kind); database.load(found) }
        files.load(found)
        imported = found.pg_bin ? { pg_bin: found.pg_bin } : {}
        if (found.copy_to) imported.copy_to = found.copy_to
        changed()
        testText = found.copy_to ? qsTr("Cloud copy goes to %1.").arg(found.copy_to.names) : ""
    }
    function changed() { connected = false; testFailed = false; testText = "" }
    function forward() {
        if (step === 2 && !recoveryKey) recoveryKey = seyf.newRecoveryKey()
        if (step === 4) seyf.finishSetup(form()); else step++
    }

    Connections {
        target: root.seyf
        function onTested(ok, text) { root.connected = ok; root.testFailed = !ok; root.testText = text }
    }

    Page {
        columnWidth: 640
        Layout.fillWidth: true
        Layout.fillHeight: true

        RowLayout {
            spacing: 12
            Layout.bottomMargin: 10
            Image { source: "icons/app.svg"; sourceSize: Qt.size(28, 28) }
            Caption { text: qsTr("Step %1 of %2").arg(root.step + 1).arg(root.titles.length); font.pixelSize: 14; Layout.fillWidth: true }
        }
        Title { text: root.titles[root.step]; Layout.fillWidth: true; Layout.bottomMargin: 8 }

        ColumnLayout {
            visible: root.step === 0
            spacing: 16
            Layout.fillWidth: true
            Body { Layout.fillWidth: true; color: Theme.muted; text: qsTr("Seyf only reads from your database. The keys are kept in Windows Credential Manager, not in a file.") }
            Field { id: name; label: qsTr("Name"); placeholder: qsTr("My shop") }
            Choice {
                id: kind
                label: qsTr("Database")
                choices: [
                    { key: "postgres", text: qsTr("PostgreSQL") },
                    { key: "mysql", text: qsTr("MySQL or MariaDB") },
                    { key: "sqlite", text: qsTr("SQLite") },
                    { key: "d1", text: qsTr("Cloudflare D1") },
                    { key: "supabase", text: qsTr("Supabase") }
                ]
                onPicked: root.changed()
            }
            DatabaseForm { id: database; seyf: root.seyf; kind: kind.key ?? "postgres"; onEdited: root.changed() }
            FilesForm { id: files; seyf: root.seyf; supabase: kind.key === "supabase"; onEdited: root.changed() }
            RowLayout {
                spacing: 8
                Button {
                    text: root.seyf.busy === "test" ? qsTr("Testing") : qsTr("Test connection")
                    enabled: database.filled && files.filled && !root.seyf.busy
                    onClicked: { root.changed(); root.seyf.testConnection(root.form()) }
                }
                Button { text: qsTr("Fill in from a .env file"); flat: true; onClicked: pickEnv.open() }
                Button { text: qsTr("Open the guide"); flat: true; onClicked: root.seyf.showGuide() }
            }
            RowLayout {
                visible: root.testText !== ""
                spacing: 10
                Badge { visible: root.testFailed || root.connected; level: root.connected ? "good" : "bad"; size: 16 }
                Body { text: root.testText; Layout.fillWidth: true }
            }
        }

        ColumnLayout {
            visible: root.step === 1
            spacing: 16
            Layout.fillWidth: true
            Body { Layout.fillWidth: true; color: Theme.muted; text: qsTr("Choose an empty folder. Another drive is better than the one Windows is on. You can add a cloud copy later in Settings.") }
            RowLayout {
                spacing: 8
                Field { id: place; label: qsTr("Folder"); text: root.seyf.defaultFolder }
                Button { text: qsTr("Browse"); Layout.alignment: Qt.AlignBottom; onClicked: pick.open() }
            }
        }

        ColumnLayout {
            visible: root.step === 2
            spacing: 16
            Layout.fillWidth: true
            Body { Layout.fillWidth: true; color: Theme.muted; text: qsTr("You need it to open a backup, not to make one. Seyf does not store it and nobody can reset it. Four or five unrelated words work well.") }
            Field { id: pass; label: qsTr("Passphrase"); secret: true; help: pass.text && pass.text.length < 12 ? qsTr("Use at least 12 characters.") : "" }
            Field { id: again; label: qsTr("Passphrase again"); secret: true; help: again.text && again.text !== pass.text ? qsTr("The two do not match yet.") : "" }
        }

        ColumnLayout {
            visible: root.step === 3
            spacing: 16
            Layout.fillWidth: true
            Body { Layout.fillWidth: true; color: Theme.muted; text: qsTr("If you forget the passphrase, this key still opens your backups. Without both, the backups are lost for good. Keep it on paper or in a password manager, not next to the backups. It is shown only now.") }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: keyText.implicitHeight + 32
                radius: 4
                color: Theme.card
                border.color: Theme.line
                TextEdit {
                    id: keyText
                    anchors.fill: parent
                    anchors.margins: 16
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.WrapAnywhere
                    text: root.recoveryKey
                    color: Theme.text
                    selectionColor: Theme.accent
                    font.family: "Cascadia Mono"
                    font.pixelSize: 15
                    Accessible.name: qsTr("Recovery key")
                }
            }
            Row {
                spacing: 8
                Button { text: qsTr("Copy"); onClicked: root.seyf.copyText(root.recoveryKey) }
                Button { text: qsTr("Save to a file"); onClicked: saveKey.open() }
            }
            CheckBox { id: kept; text: qsTr("I have stored the recovery key somewhere safe") }
        }

        ScheduleCards { visible: root.step === 4; form: root.plan; onEdited: change => root.plan = Object.assign({}, root.plan, change) }
    }

    // The button row of a Windows dialog: always visible, main action first from the right group.
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 72
        color: Theme.hover
        Rectangle { width: parent.width; height: 1; color: Theme.cardLine }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 32
            anchors.rightMargin: 32
            spacing: 8
            Button { visible: root.canCancel; text: qsTr("Cancel"); enabled: !root.seyf.busy; onClicked: root.cancelled() }
            Item { Layout.fillWidth: true }
            Button { visible: root.step > 0; text: qsTr("Back"); enabled: !root.seyf.busy; onClicked: root.step-- }
            Button {
                text: root.step < 4 ? qsTr("Next") : root.seyf.busy === "setup" ? qsTr("Creating the vault") : qsTr("Finish and back up now")
                highlighted: true
                enabled: root.ready && !root.seyf.busy
                onClicked: root.forward()
            }
        }
    }

    FileDialog { id: pickEnv; title: qsTr("Choose the .env file"); onAccepted: root.fill(root.seyf.readEnv(selectedFile)) }
    FolderDialog { id: pick; onAccepted: place.text = root.seyf.localPath(selectedFolder) }
    FileDialog { id: saveKey; fileMode: FileDialog.SaveFile; nameFilters: [qsTr("Text files (*.txt)")]; defaultSuffix: "txt"; onAccepted: root.seyf.saveRecoveryKey(selectedFile) }
}
