import QtQuick

Item {
    id: root
    property string label: ''
    property string icon: ''
    property bool active: false
    property bool primary: false
    property color swatch: 'transparent'
    signal clicked()
    LabPalette { id: tone }
    readonly property bool silver: tone.silver
    readonly property bool motion: !!studio.state.motion
    readonly property string iconName: ({
        pan: 'move', laser: 'scan', pen: 'pen', highlighter: 'highlighter',
        line: 'minus', arrow: 'arrow-up-right', rect: 'square', ellipse: 'circle',
        eraser: 'eraser', board: 'presentation', export: 'upload', undo: 'undo-2',
        image: 'image', folder: 'folder-open', grid: 'grid-2x2', full: 'maximize',
        theme: 'sun', exit: 'x', settings: 'settings'
    })[icon] || icon
    implicitWidth: Math.max(44, caption.implicitWidth + 20)
    implicitHeight: 36
    opacity: enabled ? 1 : .4
    scale: tap.pressed && enabled ? .985 : 1
    Behavior on scale { enabled: root.motion; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Behavior on opacity { enabled: root.motion; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: if (enabled) clicked()
    Keys.onSpacePressed: if (enabled) clicked()
    Keys.onReturnPressed: if (enabled) clicked()
    Rectangle {
        id: face
        objectName: 'keyFace'
        anchors.centerIn: parent
        width: parent.width - 2
        height: parent.height
        radius: 8
        color: root.primary ? tone.accentCopper : root.active ? tone.accentQuiet : tap.containsMouse ? tone.surfaceHover : tone.surfaceKey
        border.width: 1
        border.color: root.active || root.primary ? tone.accentCopper : tone.controlBorder
        Behavior on color { enabled: root.motion; ColorAnimation { duration: tone.motionQuick } }
        Rectangle {
            objectName: 'pressShade'
            anchors.fill: parent
            radius: face.radius
            color: tap.pressed ? '#22000000' : 'transparent'
            visible: tap.pressed
        }
        Row {
            anchors.centerIn: parent
            spacing: 5
            Image {
                visible: !!root.iconName
                width: 16; height: 16
                source: root.iconName ? 'icons/' + ((root.primary ? !tone.silver : tone.silver) ? 'silver' : 'dark') + '/' + root.iconName + '.svg' : ''
                sourceSize.width: 32; sourceSize.height: 32
                fillMode: Image.PreserveAspectFit
            }
            Text {
                id: caption
                visible: root.swatch.a === 0
                anchors.verticalCenter: parent.verticalCenter
                text: root.label
                color: root.primary ? tone.accentInk : root.active ? tone.accent : tone.ink
                font.family: tone.fontUi
                font.pixelSize: tone.typeSize('ui', Screen.width)
                font.weight: Font.Medium
            }
            Rectangle {
                visible: root.swatch.a > 0
                width: 17; height: 17; radius: 3
                anchors.verticalCenter: parent.verticalCenter
                color: root.swatch
                border.width: 1; border.color: tone.controlBorder
            }
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            height: 2
            width: root.active ? parent.width - 12 : 0
            color: tone.accentCopper
        }
    }
    MouseArea {
        id: tap
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.clicked()
    }
}
