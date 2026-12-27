pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: dock
    objectName: 'motionDrawer'
    property bool opened: false
    property int level: 1
    readonly property bool motion: !!studio.state.motion
    readonly property real maxLift: Math.max(90, Math.min(374,height-12))
    readonly property real midLift: Math.min(238,Math.max(152,maxLift*.65),maxLift)
    readonly property real minLift: 48
    property real lift: 0
    clip: true
    LabPalette { id: p }
    function toggle() { opened = !opened }
    function close() { opened = false }
    function target(i) { return i === 0 ? minLift : i === 1 ? midLift : maxLift }
    function settle(i) {
        level = i
        spring.stop()
        const end = opened ? target(i) : 0
        if (!motion || !visible) lift = end
        else { spring.from = lift; spring.to = end; spring.start() }
    }
    function resist(v) {
        const edge = Math.max(minLift,Math.min(maxLift,v)), distance = v-edge
        return edge + distance*.35/(1+Math.abs(distance)/78)
    }
    function projected(v,velocity) {
        const stop = v + Math.max(-140, Math.min(140,velocity*.14))
        return stop < (minLift+midLift)/2 ? 0 : stop < (midLift+maxLift)/2 ? 1 : 2
    }
    onOpenedChanged: settle(opened ? 1 : level)
    onMaxLiftChanged: if (opened) settle(level)
    onMotionChanged: if (!motion) settle(level)
    SpringAnimation { id: spring; target: dock; property: 'lift'; spring: 4.8; damping: .43; epsilon: .1 }
    Item {
        id: sheet
        visible: dock.opened || dock.lift > .1
        anchors.horizontalCenter: parent.horizontalCenter
        y: dock.height-dock.lift; width: Math.max(1,Math.min(540,dock.width-24)); height: dock.maxLift+36
        MotionGlow { anchors.fill: parent; motion: dock.motion }
        MouseArea { anchors.fill: parent; onWheel: e => e.accepted=true }
        Text {
            x: 16; y: 14; color: p.ink; font.pixelSize:12; font.weight: Font.Medium
            text: sheet.width>320 ? '光线分布   /   LUMA' : '光线'
        }
        Rectangle {
            width: 42; height: 4; y: 20; radius: 2; anchors.horizontalCenter: parent.horizontalCenter
            color: handle.pressed ? p.accent : p.track
        }
        MouseArea {
            id: handle; objectName: 'scopeHandle'; width: parent.width-48; height: 44
            preventStealing: true; cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            property real startLift
            property real startY
            property real lastY
            property double stamp
            property real velocity
            property bool moved
            onPressed: m => {
                spring.stop(); startLift=dock.lift; startY=lastY=mapToItem(dock,m.x,m.y).y
                stamp=Date.now(); velocity=0; moved=false
            }
            onPositionChanged: m => {
                if (!pressed) return
                const yy=mapToItem(dock,m.x,m.y).y, now=Date.now()
                if (Math.abs(yy-startY)>3) moved=true
                if (!moved) return
                const dt=Math.max(8,now-stamp)
                velocity=(dt>90 ? 0:velocity*.32)+.68*(lastY-yy)*1000/dt
                stamp=now;lastY=yy
                dock.lift=dock.resist(startLift+startY-yy)
            }
            onReleased: {
                const speed = Date.now()-stamp > 90 ? 0 : velocity
                dock.settle(moved ? dock.projected(dock.lift,speed) : (dock.level+1)%3)
            }
            onCanceled: dock.settle(dock.level)
        }
        Chip { objectName: 'scopeClose'; anchors.right: parent.right; anchors.rightMargin: 8; y: 7; width: 36; height: 30; label: '×'; onClicked: dock.close() }
        MotionChart {
            id: chart; x: 16; y: 46; width: Math.max(1,parent.width-32); height: dock.midLift-58
            motion: dock.motion; visible: dock.lift>dock.minLift+1
        }
        // Additional rows emerge from below the fold; dragging translates a
        // stable panel rather than regenerating the path on every pointer move.
        Column {
            x: 18; y: dock.midLift+2; width: parent.width-36; spacing: 6
            visible: dock.lift>dock.midLift && chart.total>0
            Repeater {
                model: ['暗部','中间调','高光']
                Row {
                    id: zone
                    required property string modelData
                    required property int index
                    property real proportion: chart.bins.slice([0,16,48][index],[16,48,64][index]).reduce((a,b)=>a+b,0)/Math.max(1,chart.total)
                    width: parent.width; height: Math.max(16,(dock.maxLift-dock.midLift-28)/3)
                    Text { text: zone.modelData; width: 54; anchors.verticalCenter: parent.verticalCenter; color: p.muted; font.pixelSize:11 }
                    Rectangle {
                        width: Math.max(1,zone.width-114); height: 4; radius: 2; color: p.rule; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: parent.width*zone.proportion; height: 4; radius: 2; color: zone.index===1 ? p.accent : p.muted }
                    }
                    Text { text: (zone.proportion*100).toFixed(1)+'%'; width:60; horizontalAlignment: Text.AlignRight; color:p.ink; font.family:'Consolas'; font.pixelSize:12; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
    }
}
