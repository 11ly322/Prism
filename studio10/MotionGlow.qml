pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
import QtQuick.Effects

// A conical highlight and its diffused reflection. Only the tiny backing
// texture of the rim is blurred, never the photo or the live chart.
Item {
    id: glow
    objectName: 'motionGlow'
    property bool motion: !!studio.state.motion
    readonly property bool active: motion && visible && width > 0 && height > 0
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    property real phase: 0
    property real breath: 0.5
    LabPalette { id: p }
    NumberAnimation on phase { running: glow.active; from: 0; to: 360; duration: 13200; loops: Animation.Infinite }
    SequentialAnimation on breath {
        running: glow.active; loops: Animation.Infinite
        NumberAnimation { from: 0; to: 1; duration: 2200; easing.type: Easing.InOutSine }
        NumberAnimation { from: 1; to: 0; duration: 2200; easing.type: Easing.InOutSine }
    }
    Repeater {
        model: glow.software ? 8 : 0
        Rectangle {
            required property int index
            anchors.fill: parent; anchors.margins: -2 * (index+1); radius: 15 + index*2
            color: p.lamp; opacity: (.012 + .009 * glow.breath) * (1-index/9)
        }
    }
    Loader {
        anchors.fill: parent
        active: !glow.software && glow.visible
        sourceComponent: Component {
            MultiEffect {
                source: ShaderEffectSource {
                    sourceItem: rim
                    textureSize: Qt.size(Math.max(1,Math.round(glow.width/4)), Math.max(1,Math.round(glow.height/4)))
                    smooth: true
                }
                blurEnabled: true; blurMax: 24; blur: .85
                opacity: .42 + .30*glow.breath
            }
        }
    }
    Shape {
        id: rim; anchors.fill: parent
        ShapePath {
            strokeWidth: -1
            fillGradient: ConicalGradient {
                centerX: rim.width/2; centerY: rim.height/2; angle: glow.phase
                GradientStop { position: 0; color: p.track }
                GradientStop { position: .18; color: p.track }
                GradientStop { position: .29; color: p.accent }
                GradientStop { position: .33; color: p.silver ? '#ffb59e' : '#ffc7af' }
                GradientStop { position: .39; color: p.lamp }
                GradientStop { position: .52; color: p.rule }
                GradientStop { position: .79; color: p.muted }
                GradientStop { position: 1; color: p.track }
            }
            PathRectangle { width: rim.width; height: rim.height; radius: 14 }
        }
    }
    Rectangle {
        anchors.fill: parent; anchors.margins: 1.5; radius: 12.5
        gradient: Gradient {
            GradientStop { position: 0; color: p.panel }
            GradientStop { position: 1; color: p.chrome }
        }
    }
}
