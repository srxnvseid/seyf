import QtQuick
import QtQuick.Controls

TextField {
    id: root
    signal picked(string time)
    implicitWidth: 80
    horizontalAlignment: Text.AlignHCenter
    validator: RegularExpressionValidator { regularExpression: /^([01]\d|2[0-3]):[0-5]\d$/ }
    onEditingFinished: root.picked(text)
}
