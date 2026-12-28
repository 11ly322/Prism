pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

// One right-hand surface for export defaults and application preferences.
// Native file pickers remain native; no decorative capsule geometry.
FocusScope {
    id: sheet
    objectName: 'exportPanel'
    anchors.fill: parent
    z: 500
    property bool opened: false
    property real progress: 0
    property string view: 'export'
    property bool exportingAfterClose: false
    property bool closing: false
    property var lastFocus: null
    readonly property var stateMap: studio.state
    readonly property var prefs: stateMap.exportPrefs || ({})
    readonly property bool animated: !!stateMap.motion
    readonly property color scrim: '#99000000'
    visible: opened || closing
    enabled: opened
    LabPalette { id: tone }
    Timer { id: closeTimer; interval: tone.motionDrawer + 30; onTriggered: sheet.closing = false }
    function change(key, value) { return studio.setExportPreference(key, String(value)) }
    function openFrom(item, nextView) {
        lastFocus = item
        view = nextView || 'export'
        suffix.text = prefs.suffix || ''
        exportingAfterClose = false
        closeTimer.stop()
        closing = false
        opened = true
        progress = 1
        forceActiveFocus()
    }
    function close() {
        if (!opened) return
        suffix.text = suffix.text.replace(/[. ]+$/, '')
        if (suffix.text !== prefs.suffix) change('suffix', suffix.text)
        opened = false
        progress = 0
        if (animated) { closing = true; closeTimer.restart() } else closing = false
        if (exportingAfterClose) {
            exportingAfterClose = false
            Qt.callLater(function() { studio.browse('save') })
        }
    }
    Keys.onShortcutOverride: event => { if (sheet.opened) event.accepted = true }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Escape) sheet.close()
        event.accepted = true
    }
    Rectangle {
        anchors.fill: parent
        color: sheet.scrim
        opacity: sheet.opened ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { enabled: sheet.animated; NumberAnimation { duration: tone.motionStandard } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: sheet.close() }
    }
    Rectangle {
        id: panel
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        width: Math.min(380, sheet.width - 24)
        color: tone.surfacePanel
        border.width: 1
        border.color: tone.hairline
        radius: tone.radiusPanel
        Behavior on color { enabled: sheet.animated; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
        x: sheet.opened ? sheet.width - width : sheet.width
        Behavior on x { enabled: sheet.animated; NumberAnimation { duration: tone.motionDrawer; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: sheet.view === 'settings' ? '设置' : '导出'
                    color: tone.ink; font.family: tone.fontUi
                    font.pixelSize: tone.typeSize('title', sheet.width); font.weight: Font.DemiBold
                }
                Item { Layout.fillWidth: true }
                UiButton { label: '关闭'; icon: 'x'; ghost: true; compact: true; onClicked: sheet.close() }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Chip { label: '导出'; active: sheet.view === 'export'; onClicked: sheet.view = 'export' }
                Chip { label: '设置'; active: sheet.view === 'settings'; onClicked: sheet.view = 'settings' }
                Item { Layout.fillWidth: true }
                Text {
                    text: sheet.view === 'settings' ? '' : (sheet.prefs.stage ? '最长边 3840' : '只缩小，不放大')
                    color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', sheet.width)
                }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: tone.hairline }
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true
                contentWidth: width; contentHeight: column.height
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ColumnLayout {
                    id: column; width: parent.width; spacing: 11
                    visible: sheet.view === 'export'
                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text { text: '优先格式'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 86 }
                        Chip { objectName: 'format_auto'; label: '自动'; active: sheet.prefs.format==='auto'; onClicked: sheet.change('format','auto') }
                        Chip { objectName: 'format_jpeg'; label: 'JPEG'; active: sheet.prefs.format==='jpeg'; onClicked: sheet.change('format','jpeg') }
                        Chip { objectName: 'format_png'; label: 'PNG'; active: sheet.prefs.format==='png'; onClicked: sheet.change('format','png') }
                        Chip { objectName: 'format_tiff'; label: 'TIFF 16'; visible: !sheet.prefs.stage; active: sheet.prefs.format==='tiff'; onClicked: sheet.change('format','tiff') }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: 'JPEG 质量'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 96 }
                        Rail { id: quality; objectName: 'jpegQuality'; low: 1; high: 100; value: sheet.prefs.quality || 95; Layout.fillWidth: true; onCommit: v => sheet.change('quality', Math.round(v)) }
                        Text { text: Math.round(quality.current); color: tone.accent; font.family: tone.fontData; font.pixelSize: tone.typeSize('data', sheet.width); horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 34 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: 'PNG 压缩'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 96 }
                        Rail { id: compression; low: 0; high: 9; value: sheet.prefs.compression || 0; Layout.fillWidth: true; onCommit: v => sheet.change('compression', Math.round(v)) }
                        Text { text: Math.round(compression.current); color: tone.accent; font.family: tone.fontData; font.pixelSize: tone.typeSize('data', sheet.width); horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 34 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: '长边上限'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 86 }
                        Repeater {
                            model: [0, 1280, 1920, 2560, 3840]
                            delegate: Chip {
                                required property int modelData
                                label: modelData ? String(modelData) : '原尺寸'
                                active: sheet.prefs.longEdge === modelData
                                onClicked: sheet.change('longEdge', modelData)
                            }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: tone.hairline }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: '导出位置'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 86 }
                        Chip { label: '上次位置'; active: sheet.prefs.location==='last'; onClicked: sheet.change('location','last') }
                        Chip { label: '原图目录'; active: sheet.prefs.location==='source'; onClicked: sheet.change('location','source') }
                        Chip { label: '指定目录…'; active: sheet.prefs.location==='folder'; onClicked: studio.chooseExportFolder() }
                    }
                    Text {
                        Layout.fillWidth: true; color: tone.muted; elide: Text.ElideMiddle; textFormat: Text.PlainText
                        font.family: tone.fontData; font.pixelSize: tone.typeSize('caption', sheet.width)
                        text: sheet.prefs.location==='folder' ? sheet.prefs.folder || '' : (sheet.prefs.location==='last' && sheet.prefs.last) || '跟随原图目录，无原图时使用图片目录'
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: '文件名后缀'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); Layout.preferredWidth: 86 }
                        Rectangle {
                            color: tone.surfaceField; radius: tone.radius; height: 32; Layout.fillWidth: true
                            border.width: 1; border.color: suffix.activeFocus ? tone.accentCopper : tone.controlBorder
                            TextInput {
                                id: suffix; objectName: 'exportSuffix'; anchors.fill: parent; anchors.margins: 7
                                font.family: tone.fontData; font.pixelSize: tone.typeSize('data', sheet.width); color: tone.ink; selectionColor: tone.accentQuiet; clip: true
                                maximumLength: 32; selectByMouse: true
                                validator: RegularExpressionValidator { regularExpression: /[^\\\/:*?"<>|\x00-\x1f]*/ }
                                onEditingFinished: { text = text.replace(/[. ]+$/, ''); sheet.change('suffix', text) }
                                onAccepted: sheet.forceActiveFocus()
                            }
                        }
                    }
                    Text {
                        Layout.fillWidth: true; color: tone.muted; wrapMode: Text.WordWrap
                        font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', sheet.width)
                        text: sheet.prefs.stage ? '自动记忆，画板最长边 3840 px，图片只缩小不放大。' : '自动记忆。TIFF 16 仅用于 RAW 或 16 位图，保持裁切后原尺寸。'
                    }
                }
                ColumnLayout {
                    width: parent.width; spacing: 12
                    visible: sheet.view === 'settings'
                    Text {
                        Layout.fillWidth: true; text: '应用偏好和本地数据位置保存在安装目录内。'
                        color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', sheet.width); wrapMode: Text.WordWrap
                    }
                    UiButton { label: sheet.stateMap.silver ? '切换到石墨主题' : '切换到钛银主题'; icon: 'theme'; onClicked: studio.action('theme') }
                    UiButton { objectName: 'exportMotion'; label: sheet.animated ? '动效开' : '动效关'; active: sheet.animated; onClicked: studio.action('motion') }
                    Rectangle { Layout.fillWidth: true; height: 1; color: tone.hairline }
                    Text {
                        Layout.fillWidth: true; visible: !!sheet.stateMap.dataDir; text: sheet.stateMap.dataDir || ''
                        color: tone.muted; font.family: tone.fontData; font.pixelSize: tone.typeSize('caption', sheet.width); wrapMode: Text.WrapAnywhere
                    }
                    UiButton { label: '查看导出默认设置'; icon: 'upload'; onClicked: sheet.view = 'export' }
                    Item { Layout.fillHeight: true }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                UiButton { label: '恢复默认'; ghost: true; compact: true; onClicked: { studio.resetExportSettings(); suffix.text = sheet.prefs.suffix } }
                Item { Layout.fillWidth: true }
                UiButton { objectName: 'exportDone'; label: '完成'; onClicked: sheet.close() }
                UiButton {
                    objectName: 'exportNow'; label: '导出副本…'; icon: 'upload'; primary: true
                    visible: sheet.view === 'export' && !sheet.prefs.stage
                    enabled: !!sheet.stateMap.ready && !sheet.stateMap.exporting && !sheet.stateMap.cropping
                    onClicked: { sheet.exportingAfterClose = true; sheet.close() }
                }
            }
        }
    }
    onOpenedChanged: if (!opened && lastFocus) { lastFocus.forceActiveFocus(); lastFocus = null }
}
