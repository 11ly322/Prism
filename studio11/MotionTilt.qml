import QtQuick

// Static film-card surface. Input stays on the MouseArea sibling; the card
// does not tilt, lift, glow, or scale on press.
Rectangle {
    id: panel
    required property MouseArea surface
    required property bool motion
    readonly property bool held: false
}
