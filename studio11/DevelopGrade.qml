pragma ComponentBehavior: Bound
import QtQuick

Column {
    id: root
    required property int tool
    required property var grade
    property int channel: 0
    property int band: 0
    LabPalette { id: tone }
    readonly property color accent: tone.accent
    readonly property var inputs: [0,64,128,192,255]
    readonly property var inks: ['#dfe9e7','#ff807d','#76de99','#86b4ff']
    readonly property var names: ['红','橙','黄','绿','青','蓝','紫','洋红']
    readonly property var hues: [0,30,60,120,180,240,280,320]
    function value(i) { return grade && grade.length === 53 ? Number(grade[i]) : i < 20 ? inputs[i%5] : 0 }
    function tint(offset, sat, light) { return Qt.hsla(((hues[band]+offset+360)%360)/360,sat,light,1) }
    component Caption: Text {
        font.family: tone.fontUi; font.pixelSize: 12; color: tone.ink
        verticalAlignment: Text.AlignVCenter
    }
    component Level: Item {
        id: level
        required property int keyIndex
        required property string label
        property color leftColor: '#43484a'
        property color centerColor: '#787f80'
        property color rightColor: '#d0d6d7'
        readonly property int amount: hit.pressed ? hit.draft : root.value(keyIndex)
        width: parent.width; height: 38
        Caption { height: parent.height; text: level.label; color: hit.containsMouse ? root.accent : tone.ink }
        Item {
            id: track
            objectName: 'gradeTrack'+level.keyIndex
            x: 36; width: parent.width-76; height: parent.height
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 3; radius: 1.5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: level.leftColor }
                    GradientStop { position: .5; color: level.centerColor }
                    GradientStop { position: 1; color: level.rightColor }
                }
                Rectangle { anchors.centerIn: parent; height: 11; width: 1; color: '#aeb3b4' }
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter; x: (level.amount+100)*track.width/200-width/2
                    width: 8; height: hit.containsMouse ? 17 : 14; radius: 2
                    color: hit.pressed ? root.accent : tone.ink; border.color: '#202425'
                }
            }
            MouseArea {
                id: hit
                anchors.fill: parent; anchors.leftMargin: -6; anchors.rightMargin: -6
                hoverEnabled: true; preventStealing: true; cursorShape: Qt.SizeHorCursor
                property int draft
                function updateAt(px) { draft = Math.max(-100,Math.min(100,Math.round((px-6)*200/track.width-100))) }
                onPressed: m => updateAt(m.x)
                onPositionChanged: m => { if (pressed) updateAt(m.x) }
                onReleased: studio.setGrade(level.keyIndex,draft)
                onWheel: e => { if (e.angleDelta.y) studio.setGrade(level.keyIndex,Math.max(-100,Math.min(100,level.amount+Math.sign(e.angleDelta.y)))) }
            }
        }
        Caption {
            objectName: 'gradeValue'+level.keyIndex; font.family: tone.fontData
            anchors.right: parent.right; width: 34; height: parent.height; horizontalAlignment: Text.AlignRight
            text: (level.amount > 0 ? '+' : '')+level.amount; color: level.amount ? root.accent : tone.muted
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onDoubleClicked: studio.setGrade(level.keyIndex,0) }
        }
    }
    Rectangle { width: parent.width; height: 1; color: tone.rule }
    Item {
        width: parent.width; height: 42
        Caption { height: parent.height; text: ['','色调曲线','颜色混合器','三向调色'][root.tool]; font.pixelSize: 13; font.weight: Font.DemiBold }
        Rectangle {
            objectName: 'gradeReset'; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            width: 68; height: 26; radius: tone.radius; color: resetHit.containsMouse ? tone.hover : tone.key
            Caption { anchors.centerIn: parent; text: '重置本组'; font.pixelSize: 11; color: root.accent }
            MouseArea { id: resetHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: studio.resetGrade(['','curve','hsl','wheels'][root.tool]) }
        }
    }
    Column {
        visible: root.tool === 1; width: parent.width; spacing: 10
        Row {
            width: parent.width; spacing: 4
            Repeater {
                model: 4
                delegate: Rectangle {
                    id: ch
                    required property int index
                    objectName: 'curveChannel'+index
                    width: (parent.width-12)/4; height: 26; radius: tone.radius
                    color: root.channel === index ? root.inks[index] : chHit.containsMouse ? '#414647' : '#303334'
                    Caption { anchors.centerIn: parent; text: ['RGB','R','G','B'][ch.index]; color: root.channel === ch.index ? '#191c1e' : root.inks[ch.index]; font.bold: true }
                    MouseArea { id: chHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.channel = ch.index }
                }
            }
        }
        Rectangle {
            id: pad
            objectName: 'curvePad'; width: parent.width; height: Math.min(width,230); color: tone.surfaceField; radius: tone.radius
            property int point: 2
            readonly property var points: root.inputs.map((v,i) => drag.pressed && i === point ? drag.draft : root.value(root.channel*5+i))
            function px(v) { return 10+v*(width-20)/255 }
            function py(v) { return height-10-v*(height-20)/255 }
            onPointsChanged: graph.requestPaint()
            Canvas {
                id: graph
                anchors.fill: parent
                onPaint: {
                    let c=getContext('2d'); c.clearRect(0,0,width,height)
                    c.lineWidth=1; c.strokeStyle=tone.hairline; c.beginPath()
                    for (let v of root.inputs) {
                        c.moveTo(pad.px(v),10); c.lineTo(pad.px(v),height-10)
                        c.moveTo(10,pad.py(v)); c.lineTo(width-10,pad.py(v))
                    }
                    c.stroke(); c.strokeStyle=tone.controlBorder; c.beginPath(); c.moveTo(10,height-10); c.lineTo(width-10,10); c.stroke()
                    if (!root.grade || root.grade.length !== 53) return
                    const line=studio.curve(pad.points)
                    c.strokeStyle=root.inks[root.channel]; c.lineWidth=2; c.beginPath(); c.moveTo(10,pad.py(line[0]))
                    for (let x=1;x<256;x++) c.lineTo(pad.px(x),pad.py(line[x]))
                    c.stroke()
                }
            }
            Repeater {
                model: 5
                delegate: Rectangle {
                    required property int index
                    x: pad.px(root.inputs[index])-width/2; y: pad.py(pad.points[index])-height/2
                    width: index === pad.point ? 13 : 10; height: width; radius: width/2
                    border.color: root.inks[root.channel]; border.width: 2; color: index === pad.point ? border.color : '#191b1c'
                }
            }
            MouseArea {
                id: drag
                anchors.fill: parent; preventStealing: true; cursorShape: Qt.SizeVerCursor
                property int draft
                function updateAt(py) { draft=Math.max(0,Math.min(255,Math.round(255*(height-10-py)/(height-20)))) }
                onPressed: m => { pad.point=Math.max(0,Math.min(4,Math.round((m.x-10)*4/(width-20)))); updateAt(m.y) }
                onPositionChanged: m => { if (pressed) updateAt(m.y) }
                onReleased: studio.setGrade(root.channel*5+pad.point,draft)
            }
        }
        Item {
            width: parent.width; height: 20
            Caption { text: '输入   '+root.inputs[pad.point]; color: tone.muted }
            Caption {
                anchors.right: parent.right; text: '输出   '+pad.points[pad.point]; color: tone.silver ? tone.ink : root.inks[root.channel]
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onDoubleClicked: studio.setGrade(root.channel*5+pad.point,root.inputs[pad.point]) }
            }
        }
    }
    Column {
        visible: root.tool === 2; width: parent.width
        Row {
            width: parent.width
            Repeater {
                model: 8
                delegate: Item {
                    id: swatch
                    required property int index
                    objectName: 'hslBand'+index; width: parent.width/8; height: 57
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter; y: 2; width: 26; height: 26; radius: tone.radius
                        color: 'transparent'; border.color: root.band === swatch.index ? tone.ink : bandHit.containsMouse ? tone.track : 'transparent'
                        Rectangle { anchors.centerIn: parent; width: 18; height: 18; radius: 9; color: Qt.hsla(root.hues[swatch.index]/360,.76,.61,1) }
                    }
                    Caption { y: 32; anchors.horizontalCenter: parent.horizontalCenter; text: root.names[swatch.index]; font.pixelSize: 11; color: root.band === swatch.index ? tone.ink : tone.muted }
                    MouseArea { id: bandHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.band = swatch.index }
                }
            }
        }
        Level { label: '色相'; keyIndex: 20+3*root.band; leftColor: root.tint(-32,.8,.58); centerColor: root.tint(0,.8,.58); rightColor: root.tint(32,.8,.58) }
        Level { label: '饱和'; keyIndex: 21+3*root.band; leftColor: '#77797a'; centerColor: root.tint(0,.48,.58); rightColor: root.tint(0,1,.58) }
        Level { label: '明度'; keyIndex: 22+3*root.band; leftColor: root.tint(0,.65,.18); centerColor: root.tint(0,.72,.55); rightColor: root.tint(0,.7,.92) }
    }
    Column {
        width: parent.width; visible: root.tool === 3
        Repeater {
            model: 3
            delegate: Item {
                id: zone
                required property int index
                readonly property int base: 44+3*index
                readonly property int hue: wheelHit.pressed ? wheelHit.h : root.value(base)
                readonly property int sat: wheelHit.pressed ? wheelHit.s : root.value(base+1)
                width: parent.width; height: wheel.width+22
                Rectangle { width: parent.width; height: 1; color: tone.rule; anchors.bottom: parent.bottom }
                Item {
                    id: wheel
                    objectName: 'gradeWheel'+zone.index
                    width: Math.min(124,Math.round(parent.width*.42)); height: width; anchors.verticalCenter: parent.verticalCenter
                    readonly property real r: width/2-6
                    Canvas {
                        anchors.fill: parent
                        onPaint: {
                            const c=getContext('2d'), r=wheel.r, step=Math.PI/180
                            c.clearRect(0,0,width,height); c.save(); c.translate(width/2,height/2)
                            for (let i=0;i<360;i++) {
                                c.fillStyle=Qt.hsla(i/360,.83,.55,1); c.beginPath(); c.moveTo(0,0); c.arc(0,0,r,i*step,(i+2)*step); c.closePath(); c.fill()
                            }
                            const fade=c.createRadialGradient(0,0,0,0,0,r)
                            fade.addColorStop(0,'#b9bdbe'); fade.addColorStop(1,'rgba(185,189,190,0)')
                            c.fillStyle=fade; c.beginPath(); c.arc(0,0,r,0,2*Math.PI); c.fill(); c.restore()
                        }
                    }
                    Rectangle {
                        x: wheel.width/2+wheel.r*zone.sat/100*Math.cos(zone.hue*Math.PI/180)-width/2
                        y: wheel.height/2+wheel.r*zone.sat/100*Math.sin(zone.hue*Math.PI/180)-height/2
                        width: 12; height: 12; radius: tone.radius; border.color: '#17191a'; color: 'transparent'
                        Rectangle { anchors.centerIn: parent; width: 10; height: 10; radius: tone.radius; color: 'transparent'; border.color: 'white'; border.width: 2 }
                    }
                    MouseArea {
                        id: wheelHit
                        anchors.fill: parent; preventStealing: true; cursorShape: Qt.CrossCursor
                        property int h; property int s
                        function pick(m) {
                            const x=m.x-width/2,y=m.y-height/2
                            s=Math.min(100,Math.round(Math.sqrt(x*x+y*y)*100/wheel.r))
                            h=s ? (Math.round(Math.atan2(y,x)*180/Math.PI)+360)%360 : 0
                        }
                        onPressed: m => pick(m)
                        onPositionChanged: m => { if (pressed) pick(m) }
                        onReleased: studio.setWheel(zone.index,h,s)
                    }
                }
                Column {
                    anchors.left: wheel.right; anchors.leftMargin: 10; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    Caption { height: 24; text: ['阴影','中间调','高光'][zone.index]; font.weight: Font.DemiBold }
                    Caption {
                        height: 22; text: 'H  '+zone.hue+'°    S  '+zone.sat; font.pixelSize: 11; color: zone.sat ? root.accent : tone.muted
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onDoubleClicked: studio.setWheel(zone.index,0,0) }
                    }
                    Level { label: '明度'; keyIndex: zone.base+2 }
                }
            }
        }
    }
    Caption { height: 38; font.pixelSize: 11; color: tone.muted; text: root.tool === 1 ? '上下拖动控制点 · 双击输出可复位' : '拖动调整 · 双击数值可复位' }
}
