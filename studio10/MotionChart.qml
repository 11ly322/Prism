pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: chart
    objectName: 'motionChart'
    property bool motion: !!studio.state.motion
    readonly property var bins: visible ? studio.state.hist || [] : []
    readonly property int n: bins.length
    readonly property real peak: Math.max(1, ...bins)
    readonly property int total: bins.reduce((a,b) => a+b, 0)
    property int cursorIndex: 31
    readonly property int selected: Math.min(Math.max(0,n-1),cursorIndex)
    readonly property int low: selected*4
    readonly property int count: n ? bins[selected] : 0
    readonly property real fraction: total ? count * 100 / total : 0
    readonly property bool tight: width < 340
    LabPalette { id: p }
    function selectAt(x) {
        if (n) cursorIndex = Math.max(0,Math.min(n-1,Math.round(x / Math.max(1,plot.width) * (n-1))))
    }
    // Each decimal drum takes the shorter path through a cyclic strip, including
    // across 9→0. Only the three nearest glyphs exist, even during rapid scrubs.
    component Drum: Item {
        id: drum
        required property int digit
        required property bool animate
        property real phase: 0
        property bool ready: false
        readonly property int center: Math.round(phase)
        width: 13; height: 24; clip: true
        onDigitChanged: if (ready) {
            const gap = ((digit - center) % 10 + 15) % 10 - 5
            phase = center + gap
        }
        Component.onCompleted: { phase = digit; ready = true }
        Behavior on phase { enabled: drum.ready && drum.animate; NumberAnimation { duration: 124; easing.type: Easing.OutCubic } }
        Repeater {
            model: 3
            Text {
                required property int index
                width: drum.width; height: drum.height
                y: (drum.center - drum.phase + index - 1)*height
                text: (((drum.center + index - 1) % 10)+10)%10
                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                font.family: 'Consolas'; font.pixelSize: 21; font.weight: Font.DemiBold; color: p.ink
            }
        }
    }
    Row {
        visible: !!chart.n; spacing: 0
        Text {
            text: '亮度   '; font.pixelSize: 11; color: p.muted
            anchors.verticalCenter: parent.verticalCenter
        }
        Repeater {
            model: [100,10,1]
            Drum {
                required property int modelData
                digit: Math.floor(chart.low / modelData) % 10
                animate: chart.motion && chart.visible
            }
        }
        Text {
            text: ' – '+String(chart.low+3).padStart(3,'0'); font.pixelSize: 13; font.family: 'Consolas'; color: p.muted
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    Row {
        visible: !!chart.n; anchors.right: parent.right
        Text {
            visible: !chart.tight; text: '样本占比   '; color: p.muted; font.pixelSize: 11
            anchors.verticalCenter: parent.verticalCenter
        }
        Repeater {
            model: [10000,1000,100,10,1]
            Row {
                required property int modelData
                visible: modelData !== 10000 || chart.fraction >= 99.995
                Text { visible: parent.modelData === 10; text: '.'; color: p.ink; font.pixelSize: 19 }
                Drum {
                    digit: Math.floor(Math.round(chart.fraction*100) / parent.modelData) % 10
                    animate: chart.motion && chart.visible
                }
            }
        }
        Text { text: ' %'; font.pixelSize: 13; color: p.accent; anchors.verticalCenter: parent.verticalCenter }
    }
    Text { visible: !chart.n; text: '等待亮度数据'; color: p.muted; font.pixelSize: 12 }
    Item {
        id: plot; objectName: 'scopePlot'
        x: 7; y: 35; width: Math.max(1,parent.width-14); height: Math.max(1,parent.height-55)
        visible: chart.n > 0 && chart.height > 65
        Canvas {
            id: graph; anchors.fill: parent
            // The histogram path is immutable while the cursor and halo move.
            property var samples: chart.bins
            onSamplesChanged: requestPaint()
            property color line: p.ink
            onLineChanged: requestPaint()
            onPaint: {
                const ctx = getContext('2d')
                ctx.clearRect(0,0,width,height)
                if (!samples.length) return
                const step = width / Math.max(1,samples.length-1)
                ctx.lineWidth = 1; ctx.strokeStyle = p.rule; ctx.beginPath()
                for (let k=0;k<=4;k++) {
                    const x = Math.round(width*k/4)+.5, y = Math.round(height*k/4)+.5
                    ctx.moveTo(x,0); ctx.lineTo(x,height); ctx.moveTo(0,y); ctx.lineTo(width,y)
                }
                ctx.stroke()
                ctx.beginPath(); ctx.moveTo(0,height-height*samples[0]/chart.peak)
                for (let i=1;i<samples.length;i++) ctx.lineTo(step*i,height-height*samples[i]/chart.peak)
                ctx.strokeStyle=line; ctx.lineWidth=1.6; ctx.lineJoin='round'; ctx.stroke()
                ctx.lineTo(width,height); ctx.lineTo(0,height); ctx.closePath()
                const tint=ctx.createLinearGradient(0,0,0,height)
                tint.addColorStop(0,p.silver ? '#595d646b':'#55dbdde0'); tint.addColorStop(1,'#00999ca2')
                ctx.fillStyle=tint; ctx.fill()
            }
        }
        Repeater {
            model: [0,64,128,192,255]
            Text {
                required property int modelData
                x: plot.width * modelData/255 - width * modelData/255; y: plot.height+4
                text: modelData; font.family:'Consolas'; font.pixelSize: 10; color: p.muted
            }
        }
        Rectangle {
            id: needle; objectName: 'scopeNeedle'
            x: plot.width*chart.selected/Math.max(1,chart.n-1)-.5
            width: 1; height: plot.height; color: p.accent
            Rectangle {
                id: point; objectName: 'scopePoint'; anchors.horizontalCenter: parent.horizontalCenter
                y: plot.height*(1-chart.count/chart.peak)-height/2
                width: 9; height: 9; radius: 5; color: p.accent; border.color: p.panel; border.width: 1
                Rectangle {
                    objectName: 'scopePulse'; anchors.centerIn: parent
                    width: 20; height: 20; radius: 10; color: p.accent; opacity: .22
                    SequentialAnimation on scale {
                        running: chart.motion && chart.visible && plot.visible; loops: Animation.Infinite
                        NumberAnimation { from: .82; to: 1.25; duration: 680; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 1.25; to: .82; duration: 680; easing.type: Easing.InOutSine }
                    }
                }
            }
        }
        MouseArea {
            anchors.fill: parent; anchors.margins: -7; preventStealing: true; cursorShape: Qt.CrossCursor
            onPressed: m => chart.selectAt(m.x+x)
            onPositionChanged: m => { if (pressed) chart.selectAt(m.x+x) }
            onWheel: w => {
                chart.cursorIndex = Math.max(0,Math.min(chart.n-1,chart.selected+(w.angleDelta.y>0 ? -1:1)))
                w.accepted = true
            }
        }
    }
}
