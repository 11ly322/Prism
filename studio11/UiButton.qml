import QtQuick

Rectangle {
    id: root
    property string label: ''
    property string icon: ''
    property bool primary: false
    property bool active: false
    property bool ghost: false
    property bool compact: false
    signal clicked()
    LabPalette { id: tone }
    readonly property bool interactive: enabled
    readonly property int gap: 6
    readonly property real iconSize: compact ? 15 : 16
    readonly property real textSize: tone.typeSize('ui', Screen.width)
    implicitHeight: compact ? 28 : 32
    implicitWidth: Math.max(compact ? 28 : 36,
        (icon ? iconSize + (label.length ? gap : 0) : 0) + (label.length ? metrics.width : 0) + (compact ? 16 : 20))
    TextMetrics { id: metrics; text: root.label; font.family: tone.fontUi; font.pixelSize: root.textSize; font.weight: Font.Medium }
    radius: tone.radius
    color: root.primary ? tone.accentCopper : root.active ? tone.accentQuiet : root.ghost ? 'transparent' : tone.surfaceKey
    border.width: root.ghost ? 0 : 1
    border.color: root.active ? tone.accentCopper : root.primary ? tone.accentCopper : tone.controlBorder
    opacity: enabled ? 1 : .42
    scale: tap.pressed && enabled ? .985 : 1
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: root.label
    Accessible.onPressAction: if (enabled) root.clicked()
    Keys.onSpacePressed: if (enabled) root.clicked()
    Keys.onReturnPressed: if (enabled) root.clicked()
    Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: tone.motionQuick } }
    Behavior on scale { enabled: studio.state.motion; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Behavior on opacity { enabled: studio.state.motion; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Row {
        anchors.centerIn: parent
        spacing: root.gap
        Image {
            visible: !!root.icon
            width: root.iconSize; height: root.iconSize
            source: root.icon ? 'icons/' + ((root.primary ? !tone.silver : tone.silver) ? 'silver' : 'dark') + '/' + root.icon + '.svg' : ''
            sourceSize.width: 32; sourceSize.height: 32
            fillMode: Image.PreserveAspectFit
            smooth: true
        }
        Text {
            visible: !!root.label
            text: root.label
            color: root.primary ? tone.accentInk : root.active ? tone.accent : tone.ink
            font.family: tone.fontUi
            font.pixelSize: root.textSize
            font.weight: Font.Medium
            verticalAlignment: Text.AlignVCenter
        }
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: 2
        radius: Math.max(0, root.radius - 1)
        color: 'transparent'
        border.width: root.activeFocus ? 1 : 0
        border.color: tone.accentCopper
        visible: root.activeFocus
    }
    MouseArea {
        id: tap
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: root.color = root.primary ? Qt.darker(tone.accentCopper, 1.08) : tone.surfaceHover
        onReleased: root.color = Qt.binding(function() {
            return root.primary ? tone.accentCopper : root.active ? tone.accentQuiet : root.ghost ? 'transparent' : tone.surfaceKey
        })
        onClicked: root.clicked()
    }
}
