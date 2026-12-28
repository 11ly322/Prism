import QtQuick

UiButton {
    id: control
    property bool motion: studio.state.motion
    readonly property bool silver: studio.state.silver
    implicitHeight: compact ? 26 : 28
    compact: true
}
