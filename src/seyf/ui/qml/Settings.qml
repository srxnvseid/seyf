import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// As in Windows Settings, a change is saved at once. Only forms with keys have a Save button.
Page {
    id: root
    required property var seyf
    readonly property var s: seyf.view.settings ?? ({ scheduled: false, days: [], at: "", keep_days: 30 })
    readonly property var up: seyf.updates
    signal addProject()
    title: qsTr("Settings")

    function save(form, done) {
        const error = seyf.saveSettings(form)
        if (error) seyf.said("bad", error)
        else if (done) seyf.said("good", done)
        return !error
    }
    function loadBuckets() { copy.load(s.copy_to); media.load(s.media) }
    readonly property string projectId: seyf.view.id ?? ""
    onProjectIdChanged: loadBuckets()
    Component.onCompleted: loadBuckets()
    Connections {
        target: root.seyf
        function onCopyTested(ok, text) { root.seyf.said(ok ? "good" : "bad", text) }
    }

    Body { text: qsTr("Schedule"); font.weight: Font.DemiBold; Layout.bottomMargin: 4; Accessible.role: Accessible.Heading }
    ScheduleCards { form: root.s; onEdited: change => root.save(change) }

    Group { text: qsTr("Places") }
    Card {
        icon: "folder"
        path: true
        title: qsTr("Backup folder")
        detail: root.s.vault_path ?? ""
        Button { text: qsTr("Open folder"); onClicked: root.seyf.showFolder(root.s.vault_path) }
    }
    Expander {
        icon: "cloud"
        title: qsTr("Cloud copy")
        detail: root.s.copy_to ? qsTr("On. Encrypted before it leaves this PC.") : qsTr("Off. A second copy in Cloudflare R2, Amazon S3 or Backblaze B2, encrypted before it leaves this PC.")
        BucketForm { id: copy }
        Row {
            spacing: 8
            Button { text: qsTr("Save"); enabled: copy.filled && !root.seyf.busy; onClicked: if (root.save({ copy_to: copy.value() }, qsTr("Saved. The next backup goes there too."))) copy.load(root.s.copy_to) }
            Button { text: qsTr("Test"); enabled: copy.filled && !root.seyf.busy; onClicked: root.seyf.testCopy(copy.value()) }
            Button { visible: !!root.s.copy_to; text: qsTr("Turn off"); enabled: !root.seyf.busy; onClicked: { root.save({ copy_to: { names: "" } }, qsTr("Turned off. Files already in the cloud stay there.")); copy.load(null) } }
        }
    }
    Expander {
        icon: "photo"
        title: qsTr("Files kept outside Supabase")
        detail: root.s.media ? qsTr("Included: %1").arg(root.s.media.names) : qsTr("If your app keeps photos or documents in its own R2 or S3 buckets, add them to every backup.")
        Caption { text: qsTr("Keys that can only read are enough."); Layout.fillWidth: true }
        BucketForm { id: media; several: true }
        Row {
            spacing: 8
            Button { text: qsTr("Save"); enabled: media.filled && !root.seyf.busy; onClicked: if (root.save({ media: media.value() }, qsTr("Saved. The next backup includes them."))) media.load(root.s.media) }
            Button { visible: !!root.s.media; text: qsTr("Remove"); enabled: !root.seyf.busy; onClicked: { root.save({ media: { names: "" } }, qsTr("Removed. New backups leave them out.")); media.load(null) } }
        }
    }

    Group { text: qsTr("Updates") }
    Card {
        icon: "update"
        title: qsTr("Seyf %1").arg(root.seyf.version)
        detail: root.seyf.demo ? qsTr("The demo does not connect to anything.") : root.up.checking ? qsTr("Looking for a new version") : root.up.text || qsTr("Not checked yet")
        WorkBar { visible: root.seyf.busy === "update"; seyf: root.seyf; Layout.preferredWidth: 200 }
        Button { visible: root.up.newest !== ""; flat: true; text: qsTr("What is new"); onClicked: root.seyf.showReleases() }
        Button {
            visible: root.seyf.busy !== "update"
            text: root.up.newest === "" ? qsTr("Check now") : root.up.canInstall ? qsTr("Update and restart") : qsTr("Download")
            highlighted: root.up.newest !== ""
            enabled: !root.seyf.busy && !root.up.checking && !root.seyf.demo
            onClicked: root.up.newest === "" ? root.seyf.checkUpdates() : root.up.canInstall ? root.seyf.installVersion(root.up.newest) : root.seyf.showReleases()
        }
    }
    Card {
        visible: root.up.canInstall
        icon: "sync"
        title: qsTr("Look for updates automatically")
        detail: qsTr("Asks GitHub when Seyf starts and once a day. Nothing is installed until you choose it.")
        Body { text: root.up.check ? qsTr("On") : qsTr("Off"); wrapMode: Text.NoWrap }
        Switch { checked: root.up.check; rightPadding: 0; Accessible.name: qsTr("Look for updates automatically"); onToggled: root.seyf.setUpdateCheck(checked) }
    }
    Expander {
        visible: root.up.canInstall
        icon: "restore"
        title: qsTr("Go back to an earlier version")
        detail: qsTr("If a new version does not work for you. Your backups, settings and keys stay.")
        Body { visible: root.up.earlier.length === 0; color: Theme.muted; text: root.up.text ? qsTr("There is no earlier version.") : qsTr("Choose “Check now” above to see the earlier versions."); Layout.fillWidth: true }
        Repeater {
            model: root.up.earlier
            RowLayout {
                id: earlier
                required property var modelData
                Body { text: qsTr("Version %1").arg(earlier.modelData.version) }
                Caption { text: earlier.modelData.date; Layout.fillWidth: true; Layout.leftMargin: 8 }
                Button { text: qsTr("Install and restart"); Accessible.name: qsTr("Install version %1 and restart").arg(earlier.modelData.version); enabled: !root.seyf.busy; onClicked: root.seyf.installVersion(earlier.modelData.version) }
            }
        }
    }

    Group { text: qsTr("More") }
    Card {
        icon: "add"
        title: qsTr("Another Supabase project")
        detail: qsTr("Each project has its own folder, passphrase and schedule.")
        Button { text: qsTr("Add"); onClicked: root.addProject() }
    }
    Card {
        icon: "tools"
        path: root.seyf.pgDump !== ""
        title: qsTr("PostgreSQL tools")
        detail: root.seyf.toolsIncluded ? qsTr("Included with Seyf") : root.seyf.pgDump || qsTr("Not found. Choose the folder that has pg_dump in it.")
        Button { visible: !!root.s.pg_bin; text: qsTr("Find automatically"); onClicked: root.save({ pg_bin: "" }) }
        Button { text: qsTr("Choose folder"); onClicked: pickPg.open() }
    }
    Card {
        icon: "log"
        title: qsTr("Logs")
        detail: qsTr("What each backup did. They hold no keys and no user data.")
        Button { text: qsTr("Open logs"); onClicked: root.seyf.showLogs() }
    }
    Card {
        icon: "info"
        title: qsTr("About Seyf")
        detail: qsTr("Free and open source under the MIT licence. Uses Qt, psycopg and PostgreSQL.")
    }
    FolderDialog { id: pickPg; onAccepted: root.save({ pg_bin: root.seyf.localPath(selectedFolder) }) }
}
