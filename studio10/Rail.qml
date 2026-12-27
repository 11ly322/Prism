import QtQuick
Item {
    id: rail
    property real low: 0
    property real high: 1
    property real value: 0
    property bool live: false
    property real current: area.pressed ? area.draft : value
    signal commit(real amount)
    implicitHeight: 26
    Rectangle { anchors.verticalCenter:parent.verticalCenter; x:6; width:parent.width-12; height:2; color:studio.state.silver?'#b8b8b5':'#525252'
        Rectangle { width: parent.width * Math.min(1, Math.max(0,(rail.current-rail.low)/Math.max(.001,rail.high-rail.low))); height:2; color:studio.state.silver?'#af3727':'#ed6250'
            Rectangle {anchors.verticalCenter:parent.verticalCenter; x:parent.width-width/2; width:area.containsMouse ? 7:5; height:15;radius:1;color:studio.state.silver?'#202020':'#ececea'; Behavior on width {enabled:studio.state.motion;NumberAnimation {duration:100}}}
        }
    }
    MouseArea {id:area; anchors.fill:parent; hoverEnabled:true; cursorShape:Qt.PointingHandCursor; property real draft
        function setAt(x) {draft=rail.low+Math.min(1,Math.max(0,(x-6)/(width-12)))*(rail.high-rail.low);if(rail.live)rail.commit(draft)}
        onPressed: mouse=>setAt(mouse.x)
        onPositionChanged: mouse=>{if(pressed)setAt(mouse.x)}
        onReleased: mouse=>{if(!rail.live)rail.commit(draft)}
    }
}
