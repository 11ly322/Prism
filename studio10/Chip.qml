import QtQuick
Rectangle {
    id: control
    property string label
    property bool active: false
    property bool primary: false
    property bool motion: studio.state.motion
    readonly property bool silver: studio.state.silver
    signal clicked()
    implicitWidth: Math.max(28, caption.implicitWidth + 18)
    implicitHeight: 26
    radius: 4
    opacity: enabled ? 1 : .4
    color: primary ? (silver ? '#252525':'#ecece9') : pointer.containsMouse || active ? (silver ? '#d4d4d0':'#383838') : (silver ? '#e2e2df':'#292929')
    scale: motion && pointer.pressed ? .96 : 1
    Behavior on color { enabled: control.motion; ColorAnimation { duration: 95 } }
    Behavior on scale { enabled: control.motion; SpringAnimation { spring: 5; damping: .36; epsilon: .0005 } }
    Rectangle {
        objectName: 'pressShade'; anchors.fill: parent; radius: control.radius; color: '#15000000'
        border.width: 1; border.color: '#42000000'; opacity: pointer.pressed ? 1 : 0
        Behavior on opacity { enabled: control.motion; NumberAnimation { duration: pointer.pressed ? 55 : 140 } }
        Rectangle {
            x: 2; y: 1; height: 5; width: Math.max(0,parent.width-4); radius: 2
            gradient: Gradient { GradientStop { position: 0; color: '#42000000' } GradientStop { position: 1; color: '#00000000' } }
        }
    }
    Rectangle {height:2;width:parent.width-12;anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom; visible:control.active; color:control.silver?'#ae3527':'#f26854'}
    Text { id: caption; anchors.centerIn: parent; text: control.label; color: control.primary !== control.silver ? '#171717' : '#ededeb'; font.pixelSize: control.height>=48 ? 15:12; font.weight: Font.Medium }
    MouseArea {id:pointer; anchors.fill:parent; cursorShape:Qt.PointingHandCursor; hoverEnabled:true; onClicked: control.clicked()}
}
