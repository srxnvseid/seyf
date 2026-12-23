import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// Where photos and documents are that belong to the database, or where they should go back to.
ColumnLayout {
    id: root
    required property var seyf
    property bool restoring: false
    property bool supabase: false  // its own Storage is always part of the backup
    property var buckets: []  // when restoring: the buckets the backup has files from
    signal edited()
    spacing: 16
    Layout.fillWidth: true

    readonly property bool filled: where.key === "folder" ? folder.text.trim() !== "" : where.key === "buckets" ? bucket.filled : true

    function value() {
        if (where.key === "folder") return { files_folder: folder.text }
        if (where.key === "buckets") return restoring ? { bucket: bucket.value() } : { media: bucket.value() }
        return {}
    }
    function load(found) {
        if (!found.media) return
        bucket.fill(found.media)
        where.choose("buckets")
    }

    Choice {
        id: where
        label: root.restoring ? qsTr("Put the files into") : qsTr("Photos and documents")
        choices: [
            { key: "none", text: root.restoring ? qsTr("Nowhere, only the database") : root.supabase ? qsTr("In Supabase Storage") : qsTr("There are none, or they are in the database") },
            { key: "buckets", text: root.restoring ? qsTr("New storage buckets") : root.supabase ? qsTr("Also in other storage buckets") : qsTr("In storage buckets") },
            { key: "folder", text: root.restoring ? qsTr("A folder on this PC") : root.supabase ? qsTr("Also in a folder on this PC") : qsTr("In a folder on this PC") }
        ]
        help: where.key === "buckets" ? (root.restoring ? qsTr("Name one empty bucket for each of these, in this order: %1.").arg(root.buckets.join(", "))
                                                       : qsTr("Cloudflare R2, Amazon S3, Backblaze B2, Google Cloud Storage and others that speak S3. Keys that can only read are enough."))
            : !root.restoring && where.key === "none" && !root.supabase ? qsTr("Rows often name files that are kept elsewhere. Add that place, so a restored listing still has its photos.") : ""
        onPicked: root.edited()
    }
    BucketForm { id: bucket; visible: where.key === "buckets"; several: true; onEdited: root.edited() }
    RowLayout {
        visible: where.key === "folder"
        spacing: 8
        Field { id: folder; label: root.restoring ? qsTr("New or empty folder") : qsTr("Folder"); onTextChanged: root.edited() }
        Button { text: qsTr("Browse"); Layout.alignment: Qt.AlignBottom; onClicked: pick.open() }
    }
    FolderDialog { id: pick; onAccepted: folder.text = root.seyf.localPath(selectedFolder) }
}
