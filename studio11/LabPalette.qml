// GENERATED from design/tokens.json — edit tokens.json and rebuild, not this file.
import QtQuick

QtObject {
    readonly property bool silver: !!studio.state.silver
    readonly property real unit: Math.max(.88, Math.min(1.12, Screen.width / 1440))
    readonly property color surfaceCanvas: !silver ? '#131416' : '#adb1b6'
    readonly property color surfaceChrome: !silver ? '#1d1e21' : '#c6c9cd'
    readonly property color surfacePanel: !silver ? '#242528' : '#d4d7da'
    readonly property color surfaceField: !silver ? '#191a1d' : '#bec2c7'
    readonly property color surfaceKey: !silver ? '#333539' : '#e5e7ea'
    readonly property color surfaceHover: !silver ? '#414449' : '#f4f5f6'
    readonly property color inkPrimary: !silver ? '#e7e7e8' : '#1b1d20'
    readonly property color inkSecondary: !silver ? '#aaadb2' : '#495058'
    readonly property color hairline: !silver ? '#3b3d41' : '#a4a8ad'
    readonly property color controlBorder: !silver ? '#3b3d41' : '#a4a8ad'
    readonly property color track: !silver ? '#55595e' : '#858a90'
    readonly property color accentCopper: !silver ? '#ff7356' : '#ae3018'
    readonly property color accentQuiet: !silver ? '#46312e' : '#f5e5df'
    readonly property color accentInk: !silver ? '#ffffff' : '#ffffff'
    readonly property color danger: !silver ? '#e74727' : '#e74727'
    readonly property color success: !silver ? '#aaadb2' : '#495058'
    readonly property color base: surfaceCanvas
    readonly property color chrome: surfaceChrome
    readonly property color panel: surfacePanel
    readonly property color field: surfaceField
    readonly property color key: surfaceKey
    readonly property color hover: surfaceHover
    readonly property color selected: accentQuiet
    readonly property color rule: hairline
    readonly property color ink: inkPrimary
    readonly property color muted: inkSecondary
    readonly property color accent: accentCopper
    readonly property color lamp: danger
    readonly property color border: controlBorder
    readonly property string fontUi: 'Noto Sans SC'
    readonly property string fontDisplay: 'IBM Plex Sans'
    readonly property string fontData: 'IBM Plex Mono'
    readonly property int radius: 8
    readonly property int radiusPanel: 10
    readonly property int radiusViewport: 12
    readonly property int motionQuick: 150
    readonly property int motionStandard: 220
    readonly property int motionDrawer: 260
    function typeSize(role, width) {
        if (role === 'caption') return Math.max(10, Math.min(12, 10 + 0.12 * (width / 100)))
        if (role === 'ui') return Math.max(11.75, Math.min(14, 11.75 + 0.16 * (width / 100)))
        if (role === 'title') return Math.max(17, Math.min(22, 17 + 0.3 * (width / 100)))
        if (role === 'data') return Math.max(11.5, Math.min(14, 11.5 + 0.1 * (width / 100)))
        return Math.max(12.5, Math.min(14, 11.75 + .16 * width / 100))
    }
}
