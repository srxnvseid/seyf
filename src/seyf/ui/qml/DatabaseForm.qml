import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

// Where a database is and how to get in. The same fields for backing up, for restoring and in Settings.
ColumnLayout {
    id: root
    required property var seyf
    property string kind: "postgres"
    property bool restoring: false  // the new, empty database
    property bool saved: false  // the keys are already in Credential Manager
    signal edited()
    spacing: 16
    Layout.fillWidth: true

    readonly property bool byAddress: ["postgres", "mysql", "supabase"].includes(kind)
    readonly property string kept: saved ? qsTr("Saved. Type only to change it.") : ""
    readonly property bool filled: kind === "sqlite" ? path.text.trim() !== ""
        : kind === "d1" ? account.text.trim() !== "" && database.text.trim() !== "" && (saved || token.text.trim() !== "")
        : (saved || address.text.trim() !== "") && (kind !== "supabase" || (url.text.trim() !== "" && (saved || key.text.trim() !== "")))

    function value() {
        if (kind === "sqlite") return { path: path.text }
        if (kind === "d1") return { account: account.text, database: database.text, d1_token: token.text }
        if (kind === "supabase") return { supabase_url: url.text, service_key: key.text, db_url: address.text }
        return { db_url: address.text }
    }
    function load(found) {
        url.text = found.supabase_url ?? ""; key.text = found.service_key ?? ""; address.text = found.db_url ?? ""
        path.text = found.path ?? ""; account.text = found.account ?? ""; database.text = found.database ?? ""; token.text = found.d1_token ?? ""
    }

    Field {
        id: url
        visible: root.kind === "supabase"
        label: qsTr("Project URL")
        placeholder: "https://abcdefgh.supabase.co"
        help: qsTr("In Supabase: Project Settings, Data API.")
        onTextChanged: root.edited()
    }
    Field {
        id: key
        visible: root.kind === "supabase"
        secret: true
        label: qsTr("Secret key")
        placeholder: root.kept
        help: root.restoring ? qsTr("Project Settings, API Keys: the service_role or sb_secret key. It is needed to put the files back.")
                             : qsTr("Project Settings, API Keys: the service_role or sb_secret key. It is needed to read private files.")
        onTextChanged: root.edited()
    }
    Field {
        id: address
        visible: root.byAddress
        secret: true
        label: qsTr("Database address")
        placeholder: root.kept || (root.kind === "mysql" ? "mysql://user:password@host:3306/database" : "postgresql://user:password@host:5432/database")
        help: root.kind === "supabase" ? qsTr("The Connect button, Session pooler. Put your database password in place of [YOUR-PASSWORD].")
            : root.restoring ? qsTr("A new, empty database. The user must be allowed to create tables in it.")
            : root.kind === "mysql" ? qsTr("Works with MySQL and MariaDB. A user that can only read is enough, if it may also see views, triggers and functions.")
            : qsTr("Your own server or a hosted one. The connection must be a direct or session one. A user that can only read is enough.")
        onTextChanged: root.edited()
    }
    RowLayout {
        visible: root.kind === "sqlite"
        spacing: 8
        Field {
            id: path
            label: root.restoring ? qsTr("New database file") : qsTr("Database file")
            placeholder: "C:\\app\\data.db"
            onTextChanged: root.edited()
        }
        Button { text: qsTr("Browse"); Layout.alignment: Qt.AlignBottom; onClicked: root.restoring ? newFile.open() : oldFile.open() }
    }
    Field {
        id: account
        visible: root.kind === "d1"
        label: qsTr("Account ID")
        help: qsTr("In the Cloudflare dashboard: Workers & Pages, on the right.")
        onTextChanged: root.edited()
    }
    Field {
        id: database
        visible: root.kind === "d1"
        label: root.restoring ? qsTr("ID of the new, empty database") : qsTr("Database ID")
        help: qsTr("In the Cloudflare dashboard: Storage & Databases, D1, then your database.")
        onTextChanged: root.edited()
    }
    Field {
        id: token
        visible: root.kind === "d1"
        secret: true
        label: qsTr("API token")
        placeholder: root.kept
        help: root.restoring ? qsTr("A token with the permission Account, D1, Edit.")
                             : qsTr("A token with the permission Account, D1, Edit. Cloudflare allows exports only with Edit, and the database does not answer other requests while it is exported.")
        onTextChanged: root.edited()
    }

    FileDialog { id: oldFile; title: qsTr("Choose the database file"); onAccepted: path.text = root.seyf.localPath(selectedFile) }
    FileDialog {
        id: newFile
        title: qsTr("Name the new database file")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "db"
        nameFilters: [qsTr("SQLite databases (*.db *.sqlite *.sqlite3)"), qsTr("All files (*)")]
        onAccepted: path.text = root.seyf.localPath(selectedFile)
    }
}
