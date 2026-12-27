import QtQuick

// Keep the input surface outside the transformed layer: dragging never feeds
// the projected coordinates back into the tilt calculation.
Rectangle {
    id: panel
    required property MouseArea surface
    required property bool motion
    readonly property bool held: motion && surface.pressed && surface.enabled
    readonly property bool projected: GraphicsInfo.api !== GraphicsInfo.Software
    readonly property real u: held ? Math.max(-1,Math.min(1,surface.mouseX * 2 / Math.max(1,surface.width)-1)) : 0
    readonly property real v: held ? Math.max(-1,Math.min(1,surface.mouseY * 2 / Math.max(1,surface.height)-1)) : 0
    property real pitch: held ? -v*7 : 0
    property real yaw: held ? u*8 : 0
    Behavior on pitch { enabled: panel.motion && !panel.held; SpringAnimation { spring: 5; damping: .41; epsilon: .025 } }
    Behavior on yaw { enabled: panel.motion && !panel.held; SpringAnimation { spring: 5; damping: .41; epsilon: .025 } }
    // Raster Qt has no perspective projection. It keeps planar parallax,
    // highlight, press depth and roll instead of using a shader effect.
    transform: [
        Rotation { origin.x: panel.width / 2; origin.y: panel.height / 2; axis { x: 1; y: 0; z: 0 } angle: panel.motion && panel.projected ? panel.pitch : 0 },
        Rotation { origin.x: panel.width / 2; origin.y: panel.height / 2; axis { x: 0; y: 1; z: 0 } angle: panel.motion && panel.projected ? panel.yaw : 0 },
        Translate { x: panel.motion ? -.20*panel.yaw : 0; y: panel.motion ? .20*panel.pitch : 0 }
    ]
    rotation: motion ? yaw * .14 : 0
    scale: held ? .966 : 1
    Behavior on scale { enabled: panel.motion; SpringAnimation { spring: 5; damping: .41; epsilon: .0005 } }
    // A single small specular texture is painted on press, never on drag.
    Item {
        id: specular; objectName: 'specular'
        anchors.fill: parent; anchors.margins: 1; clip: true; z: 4
        opacity: panel.held ? 1 : 0
        Behavior on opacity { enabled: panel.motion; NumberAnimation { duration: panel.held ? 65 : 185 } }
        Loader {
            active: panel.motion && specular.opacity > 0
            x: specular.width * (.5+panel.yaw/18) - width/2
            y: specular.height * (.5-panel.pitch/16) - height/2
            width: 146; height: 146
            sourceComponent: Canvas {
                onPaint: {
                    const ctx = getContext('2d')
                    const g = ctx.createRadialGradient(73,73,0,73,73,73)
                    g.addColorStop(0,'rgba(255,255,248,.35)')
                    g.addColorStop(.28,'rgba(255,255,248,.19)')
                    g.addColorStop(1,'rgba(255,255,255,0)')
                    ctx.fillStyle = g; ctx.fillRect(0,0,146,146)
                }
            }
        }
    }
}
