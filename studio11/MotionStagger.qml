import QtQuick

// Kept as a layout-neutral wrapper for existing LabStocks bindings.
// Film cards appear in place; no staggered entrance or spring.
Item {
    id: item
    required property bool motion
    required property bool inView
    required property int order
    property real rise: 1
    readonly property bool arriving: false
    function reset() { rise = 1 }
    function reveal() { rise = 1 }
}
