import QtQuick

// Motion belongs to the visual layer, not the Grid/Flickable layout geometry.
Item {
    id: item
    required property bool motion
    required property bool inView
    required property int order
    property real rise: 1
    readonly property bool arriving: enter.running
    function reset() { enter.stop(); rise=1 }
    function reveal() {
        reset()
        if (!motion || !visible || !inView) return
        rise=0
        enter.start()
    }
    onMotionChanged: if (!motion) reset()
    onVisibleChanged: if (!visible) reset()
    opacity: Math.min(1,.1+rise*1.4)
    transform: Translate { y: 15*(1-item.rise) }
    SequentialAnimation {
        id: enter
        PauseAnimation { duration: Math.min(9,Math.max(0,item.order))*19 }
        SpringAnimation { target: item; property: 'rise'; to: 1; spring: 5; damping: .40; epsilon: .002 }
    }
}
