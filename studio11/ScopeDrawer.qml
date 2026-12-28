import QtQuick

// Right-hand luminance scope. Functional chart, no rubber-band drawer or glow.
FocusScope {
    id: root
    property bool opened: false
    readonly property var bins: studio.state.hist || []
    readonly property real total: bins.reduce((a, b) => a + b, 0)
    readonly property var zones: [[0, 16], [16, 48], [48, 64]]
    LabPalette { id: tone }
    readonly property bool motion: !!studio.state.motion
    opacity: opened ? 1 : 0
    visible: opacity > .001
    enabled: opened
    z: 40
    Behavior on opacity { enabled: root.motion; NumberAnimation { duration: tone.motionDrawer; easing.type: Easing.OutCubic } }
    function toggle() { opened = !opened; if (opened) forceActiveFocus() }
    function close() { opened = false }
    Keys.onPressed: event => { if (event.key === Qt.Key_Escape) close(); event.accepted = true }
    Rectangle {
        anchors.fill: parent; color: '#66000000'
        MouseArea { anchors.fill: parent; onClicked: root.close() }
    }
    Rectangle {
        id: scopeTray
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: Math.min(340, root.width - 24)
        color: tone.surfacePanel; border.width: 1; border.color: tone.hairline
        radius: tone.radiusPanel
        transform: Translate { x: root.opened ? 0 : 18; Behavior on x { enabled: root.motion; NumberAnimation { duration: tone.motionDrawer; easing.type: Easing.OutCubic } } }
        Behavior on color { enabled: root.motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        Column {
            anchors.fill: parent; anchors.margins: 22; spacing: 14
            Row {
                width: parent.width
                Text {
                    text: '光线分析'; color: tone.ink; font.family: tone.fontUi
                    font.pixelSize: tone.typeSize('title', root.width); font.weight: Font.DemiBold
                }
                Item { width: parent.width - 110; height: 1 }
                UiButton { objectName: 'scopeClose'; label: '关闭'; icon: 'x'; ghost: true; compact: true; onClicked: root.close() }
            }
            Rectangle { width: parent.width; height: 1; color: tone.hairline }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; color: tone.muted
                text: '当前画面的亮度分布，不是传感器测量。左右两端的堆积通常意味着剪切。'
                font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width)
            }
            Rectangle {
                width: parent.width; height: 190; color: tone.surfaceField
                border.width: 1; border.color: tone.hairline; radius: tone.radius
                Canvas {
                    id: chart; anchors.fill: parent; anchors.margins: 12
                    property var data: root.bins
                    onDataChanged: requestPaint()
                    onWidthChanged: requestPaint()
                    onHeightChanged: requestPaint()
                    onPaint: {
                        const c = getContext('2d'); c.clearRect(0, 0, width, height)
                        const bins = root.bins
                        if (!bins.length) return
                        const peak = Math.max(1, ...bins)
                        c.fillStyle = tone.hairline
                        for (let i = 1; i < 4; i++) {
                            c.fillRect(0, Math.round(height * i / 4), width, 1)
                            c.fillRect(Math.round(width * i / 4), 0, 1, height)
                        }
                        c.beginPath(); c.moveTo(0, height)
                        for (let i = 0; i < bins.length; i++) {
                            const y = height - Math.sqrt(bins[i] / peak) * (height - 6)
                            c.lineTo(i * width / bins.length, y)
                            c.lineTo((i + 1) * width / bins.length, y)
                        }
                        c.lineTo(width, height); c.closePath()
                        c.fillStyle = tone.accentQuiet; c.fill()
                        c.strokeStyle = tone.accentCopper; c.lineWidth = 1.5; c.stroke()
                    }
                }
            }
            Repeater {
                model: ['暗部', '中间调', '高光']
                Row {
                    required property string modelData
                    required property int index
                    width: parent.width; height: 30
                    Text { anchors.verticalCenter: parent.verticalCenter; width: 64; text: modelData; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width) }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - 132; height: 6; radius: 3; color: tone.surfaceField
                        Rectangle {
                            width: parent.width * (root.total > 0 ? root.bins.slice(root.zones[index][0], root.zones[index][1]).reduce((a, b) => a + b, 0) / root.total : 0)
                            height: parent.height; radius: parent.radius; color: index === 1 ? tone.accentCopper : tone.inkSecondary
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter; width: 60; horizontalAlignment: Text.AlignRight
                        color: tone.ink; font.family: tone.fontData; font.pixelSize: tone.typeSize('data', root.width)
                        text: (root.total > 0 ? (root.bins.slice(root.zones[index][0], root.zones[index][1]).reduce((a, b) => a + b, 0) / root.total) * 100 : 0).toFixed(1) + '%'
                    }
                }
            }
        }
    }
}
