import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "."

ColumnLayout {
    id: root
    property var form: ({ scheduled: true, days: [1, 3, 5], at: "02:00", keep_days: 30 })
    signal edited(var change)
    spacing: 4
    Layout.fillWidth: true

    Card {
        icon: "sync"
        title: qsTr("Back up automatically")
        detail: qsTr("If this PC is off at that time, the backup is made when it is back on, online and you are signed in.")
        Body { text: root.form.scheduled ? qsTr("On") : qsTr("Off"); wrapMode: Text.NoWrap }
        Switch { checked: root.form.scheduled; rightPadding: 0; Accessible.name: qsTr("Back up automatically"); onToggled: root.edited({ scheduled: checked }) }
    }
    Card {
        icon: "calendar"
        title: qsTr("Days")
        enabled: root.form.scheduled
        DayPicker { days: root.form.days; onPicked: days => root.edited({ days: days }) }
    }
    Card {
        icon: "clock"
        title: qsTr("Time")
        detail: qsTr("24-hour clock")
        enabled: root.form.scheduled
        TimeBox { text: root.form.at; Accessible.name: qsTr("Time"); onPicked: time => { if (time !== root.form.at) root.edited({ at: time }) } }
    }
    Card {
        icon: "keep"
        title: qsTr("Delete old backups after")
        detail: qsTr("The newest good backup is never deleted.")
        ComboBox {
            readonly property var steps: [7, 14, 30, 60, 90, 180, 365]
            model: steps.map(d => qsTr("%1 days").arg(d))
            currentIndex: Math.max(0, steps.findIndex(d => d >= root.form.keep_days))
            Accessible.name: qsTr("Delete old backups after")
            onActivated: index => root.edited({ keep_days: steps[index] })
        }
    }
}
