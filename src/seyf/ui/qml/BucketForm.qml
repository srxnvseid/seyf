import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

// Address, bucket and keys of an S3-compatible place.
ColumnLayout {
    id: root
    property bool several: false
    property bool saved: false  // the keys are already in Credential Manager
    readonly property bool filled: names.text.trim() !== "" && endpoint.text.trim() !== ""
        && (saved || (keyId.text.trim() !== "" && secret.text.trim() !== ""))
    signal edited()
    spacing: 14
    Layout.fillWidth: true

    function value() {
        return { endpoint: endpoint.text, names: names.text, key_id: keyId.text, secret: secret.text }
    }
    function load(bucket) {
        endpoint.text = bucket?.endpoint ?? ""; names.text = bucket?.names ?? ""
        keyId.text = ""; secret.text = ""; saved = !!bucket
    }
    function fill(found) { endpoint.text = found.endpoint; names.text = found.names; keyId.text = found.key_id; secret.text = found.secret }

    Field { id: endpoint; label: qsTr("Address"); placeholder: "https://<account>.r2.cloudflarestorage.com"; onTextChanged: root.edited() }
    Field { id: names; label: root.several ? qsTr("Buckets, separated by commas") : qsTr("Bucket"); onTextChanged: root.edited() }
    Field { id: keyId; label: qsTr("Access key ID"); placeholder: root.saved ? qsTr("Saved. Type only to change it.") : ""; onTextChanged: root.edited() }
    Field { id: secret; secret: true; label: qsTr("Secret access key"); placeholder: root.saved ? qsTr("Saved. Type only to change it.") : ""; onTextChanged: root.edited() }
}
