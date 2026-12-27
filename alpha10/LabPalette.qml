import QtQuick

QtObject {
    readonly property bool silver: !!studio.state.silver
    readonly property color base: silver ? '#adb1b6' : '#131416'
    readonly property color chrome: silver ? '#c6c9cd' : '#1d1e21'
    readonly property color panel: silver ? '#d4d7da' : '#242528'
    readonly property color field: silver ? '#bec2c7' : '#191a1d'
    readonly property color key: silver ? '#e5e7ea' : '#333539'
    readonly property color hover: silver ? '#f4f5f6' : '#414449'
    readonly property color selected: silver ? '#f5e5df' : '#46312e'
    readonly property color rule: silver ? '#a4a8ad' : '#3b3d41'
    readonly property color track: silver ? '#858a90' : '#55595e'
    readonly property color ink: silver ? '#1b1d20' : '#e7e7e8'
    readonly property color muted: silver ? '#495058' : '#aaadb2'
    readonly property color accent: silver ? '#ae3018' : '#ff7356'
    readonly property color lamp: '#e74727'
}
