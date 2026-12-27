import QtQuick

Item {
    id: root
    required property Item viewport
    required property string original
    required property real ratio
    signal dragged(real fraction)
    readonly property real leftEdge: Math.max(0,-parent.x)
    readonly property real rightEdge: Math.min(width,viewport.width-parent.x)
    readonly property real span: Math.max(0,rightEdge-leftEdge)
    readonly property real cut: Math.round(leftEdge+ratio*span)
    Item {
        width: root.cut; height: parent.height; clip: true
        Image {
            id: before; objectName: 'splitPhoto'; width: root.width; height: root.height
            source: root.visible ? root.original : ''; cache: false; smooth: true
        }
    }
    Rectangle {
        x: root.cut-1; width: 2; height: parent.height; color: '#f9f9fa'
        Rectangle { x: 2; width: 1; height: parent.height; color: '#80000000' }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: (Math.max(0,-root.parent.y)+Math.min(root.height,root.viewport.height-root.parent.y)-height)/2
            width: 24; height: 26; radius: 4; color: handle.containsMouse || handle.pressed ? '#df4123' : '#252629'; border.color: 'white'
            Text { anchors.centerIn: parent; text: '‹ ›'; font.pixelSize: 16; color: 'white' }
        }
    }
    MouseArea {
        id: handle; objectName: 'splitHandle'
        width: 28; x: root.cut-width/2; height: parent.height
        hoverEnabled: true; preventStealing: true; cursorShape: Qt.SplitHCursor
        onPositionChanged: m => {
            if (!pressed || !root.span) return
            const x = mapToItem(root,m.x,m.y).x
            root.dragged(Math.max(0,Math.min(1,(x-root.leftEdge)/root.span)))
        }
        onDoubleClicked: root.dragged(.5)
    }
}
