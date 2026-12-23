pragma Singleton
import QtQuick

// Colours of WinUI 3. The accent is the one chosen in Windows Settings.
QtObject {
    readonly property SystemPalette system: SystemPalette {}
    readonly property bool dark: Application.styleHints.colorScheme === Qt.Dark
    readonly property color accent: system.accent
    readonly property color base: dark ? "#202020" : "#f3f3f3"
    readonly property color text: dark ? "#ffffff" : "#e4000000"
    readonly property color muted: dark ? "#c5ffffff" : "#9e000000"
    readonly property color card: dark ? "#0dffffff" : "#b3ffffff"
    readonly property color cardLine: dark ? "#33000000" : "#0f000000"
    readonly property color line: dark ? "#26ffffff" : "#1f000000"
    readonly property color hover: dark ? "#0fffffff" : "#0a000000"
    readonly property color pressed: dark ? "#0affffff" : "#06000000"
    readonly property color good: dark ? "#6ccb5f" : "#0f7b0f"
    readonly property color warn: dark ? "#fce100" : "#9d5d00"
    readonly property color bad: dark ? "#ff99a4" : "#c42b1c"
    readonly property color levelText: dark ? "#000000" : "#ffffff"
    readonly property string display: "Segoe UI Variable Display"

    function level(name) { return name === "good" ? good : name === "warn" ? warn : bad }
    function levelBack(name) {
        return name === "good" ? (dark ? "#393d1b" : "#dff6dd") : name === "warn" ? (dark ? "#433519" : "#fff4ce") : (dark ? "#442726" : "#fde7e9")
    }
}
