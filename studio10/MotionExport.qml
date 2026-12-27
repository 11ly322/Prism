pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

// One capsule changes geometry; its controls keep their final layout during motion.
FocusScope {
    id: sheet
    objectName: 'exportPanel'
    z: 500
    property bool opened: false
    property real progress: 0
    property rect origin: Qt.rect(width - 90, 12, 64, 28)
    readonly property var stateMap: studio.state
    readonly property var prefs: stateMap.exportPrefs || ({})
    readonly property bool animated: !!stateMap.motion
    readonly property real panelW: Math.min(508, width - 30)
    readonly property real panelH: Math.min(452, height - 28)
    readonly property real targetX: Math.max(15, Math.min(width-panelW-15, origin.x+origin.width-panelW))
    readonly property real targetY: Math.max(14, Math.min(height-panelH-14, origin.y+origin.height+8))
    property bool exportingAfterClose: false
    visible: opened || progress > 0
    enabled: visible
    LabPalette { id: tone }
    function change(key,value) { return studio.setExportPreference(key,String(value)) }
    function openFrom(item) {
        if (opened) return
        if (item && progress === 0) {
            const at = item.mapToItem(sheet,0,0)
            origin = Qt.rect(at.x,at.y,item.width,item.height)
        }
        suffix.text = prefs.suffix || ''
        exportingAfterClose = false
        opened = true
        forceActiveFocus()
        animateTo(1)
    }
    function close() {
        if (!opened) return
        suffix.text = suffix.text.replace(/[. ]+$/, '')
        if (suffix.text !== prefs.suffix) change('suffix',suffix.text)
        opened = false
        animateTo(0)
    }
    function animateTo(goal) {
        morph.stop()
        if (!animated || Math.abs(progress-goal)<.001) { progress = goal; settled(); return }
        morph.to = goal
        morph.duration = Math.max(100, (goal ? 365 : 285) * Math.abs(progress-goal))
        morph.start()
    }
    function settled() {
        if (!opened && exportingAfterClose) {
            exportingAfterClose = false
            Qt.callLater(function() { studio.browse('save') })
        }
    }
    NumberAnimation {
        id: morph; target: sheet; property: 'progress'
        easing.type: Easing.BezierSpline
        easing.bezierCurve: [.18,.74,.17,1,1,1]
        onFinished: sheet.settled()
    }
    Rectangle { anchors.fill: parent; color: '#14161a'; opacity: .40 * sheet.progress }
    MouseArea {
        anchors.fill: parent; acceptedButtons: Qt.AllButtons
        onClicked: sheet.close()
        onWheel: event => event.accepted = true
    }
    component Caption: Text {
        color: tone.ink; font.pixelSize: 13
        verticalAlignment: Text.AlignVCenter
    }
    component ValueLabel: Caption { color: tone.accent; font.family: 'Consolas'; horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 32 }
    component Field: Caption { Layout.preferredWidth: 94; color: tone.muted }
    component Option: Chip { Layout.fillWidth: true; Layout.preferredWidth: 1; implicitHeight: 32 }
    component Rule: Rectangle { width: parent.width; height: 1; color: tone.rule }
    Rectangle {
        id: card; objectName: 'exportCapsule'; clip: true
        readonly property real p: sheet.progress
        readonly property real stretch: p*(1-p)
        width: sheet.origin.width + (sheet.panelW-sheet.origin.width)*(p+.24*stretch)
        height: sheet.origin.height + (sheet.panelH-sheet.origin.height)*(p-.35*stretch)
        x: (sheet.origin.x+sheet.origin.width/2)*(1-p) + (sheet.targetX+sheet.panelW/2)*p-width/2
        y: (sheet.origin.y+sheet.origin.height/2)*(1-p) + (sheet.targetY+sheet.panelH/2)*p-height/2
        radius: Math.min(height/2, width/2, sheet.origin.height*.5*(1-p)+12*p+72*stretch)
        color: tone.panel; border.color: tone.track
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        Rectangle {
            anchors.fill: parent; radius: card.radius; color: tone.key
            opacity: Math.max(0,1-1.8*card.p)
            Rectangle { width: parent.width*.48; anchors.centerIn: parent; height: 2; radius: 1; color: tone.accent }
        }
        Column {
            id: body; width: sheet.panelW - 40; spacing: 10
            anchors.centerIn: parent; opacity: Math.min(1, Math.max(0, (card.p-.67)*3.04))
            visible: opacity > 0; enabled: sheet.opened && card.p > .92
            RowLayout {
                width: parent.width
                Rectangle { width: 3; height: 18; color: tone.lamp }
                Caption { text: '导出设置'; font.pixelSize: 17; font.weight: Font.DemiBold }
                Caption { text: '  OUTPUT'; color: tone.muted; font.pixelSize: 10; font.letterSpacing: 1.8; Layout.fillWidth: true }
                Chip { label: '恢复默认'; onClicked: { studio.resetExportSettings(); suffix.text = sheet.prefs.suffix } }
            }
            Rule {}
            RowLayout {
                width: parent.width; spacing: 5
                Field { text: '优先格式' }
                Option { objectName: 'format_auto'; label: '自动'; active: sheet.prefs.format==='auto'; onClicked: sheet.change('format','auto') }
                Option { objectName: 'format_jpeg'; label: 'JPEG'; active: sheet.prefs.format==='jpeg'; onClicked: sheet.change('format','jpeg') }
                Option { objectName: 'format_png'; label: 'PNG'; active: sheet.prefs.format==='png'; onClicked: sheet.change('format','png') }
                Option { objectName: 'format_tiff'; label: 'TIFF 16'; visible: !sheet.prefs.stage; active: sheet.prefs.format==='tiff'; onClicked: sheet.change('format','tiff') }
            }
            RowLayout {
                width: parent.width
                Field { text: 'JPEG 质量' }
                Rail { id: quality; objectName: 'jpegQuality'; low: 1; high: 100; value: sheet.prefs.quality || 95; Layout.fillWidth: true; onCommit: v => sheet.change('quality',Math.round(v)) }
                ValueLabel { text: Math.round(quality.current) }
            }
            RowLayout {
                width: parent.width
                Field { text: 'PNG 无损压缩' }
                Rail { id: compression; low: 0; high: 9; value: sheet.prefs.compression || 0; Layout.fillWidth: true; onCommit: v => sheet.change('compression',Math.round(v)) }
                ValueLabel { text: Math.round(compression.current) }
            }
            RowLayout {
                width: parent.width
                Field { text: '长边上限 · px' }
                Repeater {
                    model: [0,1280,1920,2560,3840]
                    Option {
                        required property int modelData
                        label: modelData ? String(modelData) : '原尺寸'
                        active: sheet.prefs.longEdge === modelData
                        onClicked: sheet.change('longEdge',modelData)
                    }
                }
            }
            Rule {}
            RowLayout {
                width: parent.width
                Field { text: '导出位置' }
                Option { label: '上次位置'; active: sheet.prefs.location==='last'; onClicked: sheet.change('location','last') }
                Option { label: '原图目录'; active: sheet.prefs.location==='source'; onClicked: sheet.change('location','source') }
                Option { label: '指定目录…'; active: sheet.prefs.location==='folder'; onClicked: studio.chooseExportFolder() }
            }
            Caption {
                width: parent.width; color: tone.muted; elide: Text.ElideMiddle; textFormat: Text.PlainText
                text: sheet.prefs.location==='folder' ? sheet.prefs.folder || '' : (sheet.prefs.location==='last' && sheet.prefs.last) || '跟随原图目录，无原图时使用图片目录'
            }
            RowLayout {
                width: parent.width
                Field { text: '文件名后缀' }
                Rectangle {
                    color: tone.field; radius: 4; height: 32; Layout.fillWidth: true
                    border.color: suffix.activeFocus ? tone.accent : tone.rule
                    TextInput {
                        id: suffix; objectName: 'exportSuffix'; anchors.fill: parent; anchors.margins: 7
                        font.pixelSize: 13; color: tone.ink; selectionColor: tone.accent; clip: true
                        maximumLength: 32; selectByMouse: true
                        validator: RegularExpressionValidator { regularExpression: /[^\\\/:*?"<>|\x00-\x1f]*/ }
                        onEditingFinished: { text = text.replace(/[. ]+$/, ''); sheet.change('suffix',text) }
                        onAccepted: sheet.forceActiveFocus()
                    }
                }
            }
            Caption {
                width: parent.width; color: tone.muted; font.pixelSize: 12
                text: sheet.prefs.stage ? '自动记忆 · 画板最长边 3840 px，图片只缩小不放大。' : '自动记忆 · TIFF 16 仅供 RAW / 16 位图，始终保持裁切后原尺寸。'
            }
            RowLayout {
                width: parent.width
                Chip { objectName: 'exportMotion'; label: sheet.animated ? '动效开' : '动效关'; active: sheet.animated; implicitHeight: 34; onClicked: studio.action('motion') }
                Item { Layout.fillWidth: true }
                Chip { objectName: 'exportDone'; label: '完成'; implicitHeight: 34; implicitWidth: 88; onClicked: sheet.close() }
                Chip {
                    objectName: 'exportNow'; label: '导出副本…'; primary: true; implicitHeight: 34; implicitWidth: 120
                    visible: !sheet.prefs.stage
                    enabled: !!sheet.stateMap.ready && !sheet.stateMap.exporting && !sheet.stateMap.cropping
                    onClicked: { sheet.exportingAfterClose = true; sheet.close() }
                }
            }
        }
    }
}
