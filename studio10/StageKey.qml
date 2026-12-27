import QtQuick

Item {
    id: key
    property string label
    property string icon
    property bool active: false
    property bool primary: false
    property color swatch: 'transparent'
    readonly property bool silver: !!studio.state.silver
    readonly property bool motion: !!studio.state.motion
    readonly property color face: silver ? '#242423' : '#eeeeec'
    readonly property color accent: silver ? '#ae3527' : '#f26854'
    signal clicked()
    implicitWidth: Math.max(56, caption.implicitWidth + 18)
    implicitHeight: 56
    opacity: enabled ? 1 : .38
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: if (enabled) clicked()

    Rectangle {
        anchors.centerIn: parent
        width: parent.width - 6
        height: key.icon ? 48 : 36
        radius: 4
        color: key.primary ? key.face : tap.pressed || tap.containsMouse || key.active
            ? (key.silver ? '#d1d1ce' : '#393939') : 'transparent'
        objectName: 'keyFace'; scale: key.motion && tap.pressed ? .96 : 1
        Behavior on scale { enabled: key.motion; SpringAnimation { spring: 5; damping: .36; epsilon: .0005 } }
        Rectangle {
            objectName: 'pressShade'; anchors.fill: parent; radius: parent.radius; color: '#15000000'
            border.width: 1; border.color: '#42000000'; opacity: tap.pressed ? 1 : 0
            Behavior on opacity { enabled: key.motion; NumberAnimation { duration: tap.pressed ? 55 : 140 } }
            Rectangle {
                x: 2; y: 1; height: 6; width: Math.max(0,parent.width-4); radius: 2
                gradient: Gradient { GradientStop { position: 0; color: '#42000000' } GradientStop { position: 1; color: '#00000000' } }
            }
        }
        Behavior on color { enabled: key.motion; ColorAnimation { duration: 100 } }
        Column {
            anchors.centerIn: parent
            spacing: 2
            Canvas {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !!key.icon
                width: 20; height: 20
                property string glyph: key.icon
                property color ink: caption.color
                onGlyphChanged: requestPaint()
                onInkChanged: requestPaint()
                onPaint: {
                    const c = getContext('2d')
                    c.clearRect(0, 0, width, height)
                    c.strokeStyle = ink
                    c.lineCap = 'round'; c.lineJoin = 'round'; c.lineWidth = 1.4
                    c.beginPath()
                    function line(...v) {
                        c.moveTo(v[0],v[1])
                        for (let i=2; i<v.length; i+=2) c.lineTo(v[i],v[i+1])
                    }
                    function ring(x,y,r) { c.moveTo(x+r,y); c.arc(x,y,r,0,Math.PI*2) }
                    switch (glyph) {
                    case 'pan': line(2,10,18,10); line(10,2,10,18); line(7,5,10,2,13,5); line(7,15,10,18,13,15); line(5,7,2,10,5,13); line(15,7,18,10,15,13); break
                    case 'laser': ring(10,10,5); ring(10,10,1); line(10,1,10,3); line(10,17,10,19); line(1,10,3,10); line(17,10,19,10); break
                    case 'pen': line(2,18,3,14,15,2,18,5,6,17,2,18); line(12,5,15,8); break
                    case 'highlighter': line(3,14,6,11,5,10,13,2,18,7,10,15,9,14,7,16,3,14); line(2,18,11,18); break
                    case 'arrow': line(3,17,17,3,17,12); line(17,3,8,3); break
                    case 'rect': c.rect(2,4,16,12); break
                    case 'ellipse': ring(10,10,7); break
                    case 'line': line(3,17,17,3); break
                    case 'board': c.rect(2,3,16,12); line(7,18,13,18); line(10,15,10,18); line(5,12,12,5); break
                    case 'export': line(3,12,3,17,17,17,17,12); line(10,13,10,2); line(5,7,10,2,15,7); break
                    case 'eraser': line(7,17,2,12,12,2,18,8,9,17,7,17); line(6,8,12,14); line(9,17,18,17); break
                    case 'undo': line(7,3,2,8,7,13); line(2,8,12,8); c.quadraticCurveTo(18,8,18,16); break
                    case 'image': c.rect(2,3,16,14); ring(7,8,1.5); line(3,16,8,12,10,14,15,9,18,12); break
                    case 'folder': line(2,16,2,4,8,4,10,6,18,6,18,16,2,16); line(2,9,18,9); break
                    case 'grid': for (let x of [3,11]) for (let y of [3,11]) c.rect(x,y,6,6); break
                    case 'full': line(2,7,2,3,7,3); line(13,3,18,3,18,7); line(2,13,2,17,7,17); line(13,17,18,17,18,13); break
                    case 'theme': ring(10,10,7); line(10,3,10,17); line(13,6,13,14); line(15,8,15,12); break
                    case 'exit': line(4,4,16,16); line(4,16,16,4); break
                    }
                    c.stroke()
                }
            }
            Text {
                id: caption
                anchors.horizontalCenter: parent.horizontalCenter
                visible: key.swatch.a === 0
                text: key.label
                color: key.primary ? (key.silver ? '#ffffff' : '#171717') : key.face
                font.pixelSize: key.icon ? 11 : 13
                font.weight: Font.Medium
            }
        }
        Rectangle {
            visible: key.swatch.a > 0
            anchors.centerIn: parent; width: 17; height: 17; radius: 3
            color: key.swatch; border.color: '#40000000'
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom
            height: 2; color: key.accent
            width: key.active ? parent.width * .6 : 0
            Behavior on width { enabled: key.motion; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        }
    }
    MouseArea {
        id: tap; anchors.fill: parent; hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: key.clicked()
    }
}
