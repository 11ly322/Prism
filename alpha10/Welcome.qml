pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: root
    property bool motion: true
    signal openFile()
    signal openFolder()

    LabPalette { id: tone }
    readonly property color accent: tone.accent
    readonly property real artWidth: Math.max(0, Math.min(width, height * 1.58, 900))
    readonly property real gap: Math.max(12, Math.min(28, height * 0.042))
    property real entrance: 0
    Component.onCompleted: entrance = 1
    Behavior on entrance {
        enabled: root.motion
        NumberAnimation { duration: 580; easing.type: Easing.OutCubic }
    }

    Column {
        width: root.width
        anchors.centerIn: parent
        anchors.verticalCenterOffset: root.motion ? (1 - root.entrance) * 12 : 0
        opacity: root.motion ? root.entrance : 1
        spacing: root.gap

        Canvas {
            id: glass
            anchors.horizontalCenter: parent.horizontalCenter
            width: root.artWidth
            height: width / 3.6
            scale: root.motion ? 0.965 + 0.035 * root.entrance + (hover.hovered ? 0.022 : 0) : 1
            Behavior on scale {
                enabled: root.motion
                NumberAnimation { duration: 330; easing.type: Easing.OutCubic }
            }
            HoverHandler { id: hover }
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                c.scale(width / 720, height / 200)
                c.lineJoin = "round"
                function path(points, ink, weight, fill) {
                    c.beginPath()
                    c.moveTo(points[0], points[1])
                    for (let i = 2; i < points.length; i += 2)
                        c.lineTo(points[i], points[i+1])
                    if (fill) {
                        c.closePath()
                        c.fillStyle = fill
                        c.fill()
                    }
                    c.strokeStyle = ink
                    c.lineWidth = weight
                    c.stroke()
                }
                function glow(x, y, r, color) {
                    const g = c.createRadialGradient(x, y, 0, x, y, r)
                    g.addColorStop(0, color)
                    g.addColorStop(1, "rgba(16,18,22,0)")
                    c.fillStyle = g
                    c.fillRect(x-r, y-r, r*2, r*2)
                }
                glow(359, 104, 102, "rgba(239,66,35,0.18)")
                const face = c.createLinearGradient(282, 88, 421, 157)
                face.addColorStop(0, "rgba(245,230,223,0.32)")
                face.addColorStop(0.26, "rgba(156,150,145,0.08)")
                face.addColorStop(0.72, "rgba(152,157,170,0.09)")
                face.addColorStop(1, "rgba(201,207,221,0.32)")
                path([351,18, 378,28, 465,177, 438,168], "#87919a", 0.9, face)
                path([264,168, 438,168, 465,177, 291,177], "#878b8e", 0.85, face)
                path([291,177, 378,28], "rgba(230,234,240,0.26)", 0.85)
                path([264,168, 351,18, 438,168], "#f04a28", 1.4, face)
                path([273,163, 351,28, 429,163], "rgba(246,240,235,0.29)", 0.8)
                const beam = c.createLinearGradient(5, 0, 301, 0)
                beam.addColorStop(0, "rgba(235,238,242,0)")
                beam.addColorStop(1, "#ffffff")
                for (const w of [12, 5, 1.5]) {
                    c.globalAlpha = w === 1.5 ? 1 : 0.08
                    path([5,152, 301,104], beam, w)
                }
                const colors = ["#ff887c", "#ffb572", "#ffe99a", "#b2c46e", "#68ae85", "#70d9ff", "#91a4ff", "#c69aff"]
                for (let i = 0; i < colors.length; ++i) {
                    const y = 86 + i * 3.8
                    const x = 351 + (y - 18) * 0.58
                    const ray = c.createLinearGradient(x, 0, 716, 0)
                    ray.addColorStop(0, colors[i])
                    ray.addColorStop(1, "rgba(16,18,22,0)")
                    c.globalAlpha = 0.48
                    path([301,104, x,y], colors[i], 1)
                    const line = [x,y, 716,16+i*23]
                    c.globalAlpha = 0.105
                    path(line, ray, 7)
                    c.globalAlpha = 0.98
                    path(line, ray, 1.55)
                }
                c.globalAlpha = 1
                glow(301,104,25,"rgba(255,243,234,0.66)")
                glow(301,104,6,"#ffffff")
                glow(398,99,29,"rgba(231,236,255,0.38)")
                glow(351,18,12,"rgba(255,90,50,0.53)")
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 12
            Text {
                id: brand
                text: "Prism"
                color: tone.ink
                font.pixelSize: root.height < 460 ? 36 : 46
                font.weight: Font.DemiBold
                font.letterSpacing: -1.2
            }
            Text {
                anchors.baseline: brand.baseline
                text: "10  Studio"
                color: tone.muted
                font.pixelSize: brand.font.pixelSize * 0.58
                font.weight: Font.Light
            }
            Rectangle {
                anchors.verticalCenter: brand.verticalCenter
                width: 64; height: 24; radius: 4
                color: tone.selected
                Text {
                    anchors.centerIn: parent
                    text: "Alpha 5"
                    font.pixelSize: 12
                    font.weight: Font.Medium
                    color: root.accent
                }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 12
            WelcomeButton { primary: true; onActivated: root.openFile() }
            WelcomeButton { primary: false; onActivated: root.openFolder() }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "也可以将图片或文件夹拖放到这里"
            color: tone.muted
            font.pixelSize: 13
        }
    }

    component WelcomeButton: Rectangle {
        id: button
        required property bool primary
        signal activated()
        objectName: primary ? 'welcomeOpen' : 'welcomeFolder'
        width: 128; height: 26; radius: 4
        readonly property bool hot: mouse.containsMouse || activeFocus
        color: primary ? (hot ? "#d83b1b" : "#c53619") : (hot ? tone.hover : tone.key)
        border.color: activeFocus ? "#ffffff" : primary ? "transparent" : hot ? tone.track : tone.rule
        scale: !root.motion ? 1 : mouse.pressed ? 0.975 : hot ? 1.025 : 1
        Behavior on color { enabled: root.motion; ColorAnimation { duration: 140 } }
        Behavior on scale { enabled: root.motion; NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
        activeFocusOnTab: true
        Keys.onSpacePressed: activated()
        Keys.onReturnPressed: activated()
        Accessible.role: Accessible.Button
        Accessible.name: label.text
        Accessible.onPressAction: activated()
        Row {
            anchors.centerIn: parent
            spacing: 9
            Canvas {
                width: 20; height: 20; scale: .8
                property color stroke: label.color
                onStrokeChanged: requestPaint()
                anchors.verticalCenter: parent.verticalCenter
                onPaint: {
                    const c = getContext("2d")
                    c.reset()
                    c.strokeStyle = label.color
                    c.lineWidth = 1.55
                    c.lineJoin = "round"
                    c.lineCap = "round"
                    c.beginPath()
                    if (button.primary) {
                        c.roundedRect(2, 3, 16, 14, 2, 2)
                        c.moveTo(2, 14); c.lineTo(7, 9); c.lineTo(11, 13)
                        c.lineTo(14, 10); c.lineTo(18, 14)
                        c.moveTo(14.2, 7); c.arc(13, 7, 1.2, 0, 2*Math.PI)
                    } else {
                        c.moveTo(2, 6); c.lineTo(2, 3.5); c.lineTo(8, 3.5)
                        c.lineTo(10.5, 6); c.lineTo(18, 6); c.lineTo(18, 16.5)
                        c.lineTo(2, 16.5); c.closePath()
                        c.moveTo(2, 8.5); c.lineTo(18, 8.5)
                    }
                    c.stroke()
                }
            }
            Text {
                id: label
                text: button.primary ? "打开图片" : "打开文件夹"
                color: button.primary ? "white" : tone.ink
                font.pixelSize: 12
                font.weight: Font.DemiBold
            }
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: button.activated()
        }
    }
}
