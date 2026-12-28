pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import QtQuick.Layouts

Window {
    id: win
    objectName: 'studioWindow'
    visible: true
    property real launch: 0
    width: 1240; height: 800; minimumWidth: 780; minimumHeight: 540
    color: tone.base
    LabPalette { id: tone }
    Behavior on color { enabled: motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
    NumberAnimation { id: launchAnim; target: win; property: 'launch'; from: 0; to: 1; duration: 240; easing.type: Easing.OutCubic }
    Component.onCompleted: if (motion) launchAnim.start(); else launch = 1
    property var s: studio.state
    property string page: 'workbench'
    property bool motion: s.motion
    property bool edit: false
    property bool clean: false
    property bool strip: true
    property bool library: true
    property int position: s.index
    property bool loaded: s.ready
    property string message: ''
    readonly property bool compact: width < 1050
    readonly property bool working: position >= 0 && !clean
    readonly property bool editable: loaded && !s.exporting
    readonly property color accent: tone.accent
    readonly property color muted: tone.muted
    readonly property color panel: tone.panel
    readonly property color rule: tone.rule
    title: (loaded ? s.name + '  —  ' : '') + 'Prism 11 Studio'
    readonly property bool cropping: !!s.cropping
    function openSettings() {
        if (cropping) return
        if (s.playing) studio.play()
        clean=false
        scopeDock.close()
        exportPanel.openFrom(settingsKey, 'settings')
    }
    function openExport() {
        if (cropping || !editable) return
        if (s.playing) studio.play()
        clean=false
        scopeDock.close()
        exportPanel.openFrom(exportKey, 'export')
    }
    function showPage(next) {
        if (cropping) return
        if (next !== 'workbench' && (!loaded || position < 0)) {
            studio.browse(next === 'library' ? 'folder' : 'open')
            return
        }
        page = next
        applyPage()
    }
    function applyPage() {
        if (page === 'workbench') {
            clean=false; edit=false; filmMode=false
            scopeDock.close()
        } else if (page === 'library') {
            clean=false; edit=false; filmMode=false; library=true; strip=true
        } else if (page === 'adjust') {
            clean=false; edit=true; filmMode=false; library=false
        } else if (page === 'film') {
            clean=false; edit=false; filmMode=true; library=false
        }
    }
    onPageChanged: applyPage()
    Shortcut { sequence: 'J'; enabled: !exportPanel.opened && !cropping && loaded; onActivated: studio.action('clipping') }
    Shortcut { sequence: 'H'; enabled: !exportPanel.opened && !cropping && loaded && !clean && page !== 'workbench'; onActivated: scopeDock.toggle() }
    onCleanChanged: if (clean) scopeDock.close()
    function startCrop() {
        if (!editable || cropping || s.busy) return
        clean=false; filmMode=false; edit=true; page='adjust'; developTool=0
        view.fit()
        scopeDock.close(); studio.beginCrop()
    }
    onCroppingChanged: if (cropping) crop.restore(s.crop || [0,0,1,1])
    function applyCrop() {
        if (!cropping || s.busy || !loaded) return
        const r=crop.box
        studio.setCrop(r.x,r.y,r.width,r.height)
    }
    property bool filmMode: false
    property bool sheetMode: false
    property bool splitMode: false
    property real splitRatio: .5
    readonly property bool showFilm: working && filmMode
    readonly property bool needSheet: showFilm && loaded && sheetMode
    readonly property var recipe: {
        const values = s.film || []
        return [0,100,0,0,0,0,0,0,0,50,0,0].map((v,i) => values[i] ?? v)
    }
    property int lastStock: 1
    onRecipeChanged: if (recipe[0]) lastStock = recipe[0]
    onNeedSheetChanged: if (needSheet) Qt.callLater(requestSheet)
    function requestSheet() { if (needSheet) studio.filmSheet() }
    function toggleFilm() {
        if (position < 0) return
        showPage(page === 'film' ? 'adjust' : 'film')
    }
    function toggleDevelop() {
        showPage('adjust')
    }
    function toggleSplit() {
        if (!splitMode && s.comparing) studio.action('compare')
        splitMode = !splitMode
    }
    property int developTool: 0
    onDevelopToolChanged: scroll.contentY = 0
    DevelopLuts {}
    onPositionChanged: {
        if (view) view.fit()
        if (rack) rack.preview(0)
        if (needSheet) Qt.callLater(requestSheet)
    }
    onLoadedChanged: {
        if (loaded && page === 'workbench') { page = 'adjust'; applyPage() }
    }
    function step(n) { studio.go(position + n) }
    function hint(str) { message = str; dismiss.restart() }
    Connections { target: studio; function onNotice(str) { win.hint(str) } }
    Timer { id: dismiss; interval: 2800; onTriggered: win.message = '' }
    Shortcut { sequence: 'Ctrl+O'; enabled: !exportPanel.opened && !cropping; onActivated: studio.browse('open') }
    Shortcut { sequence: 'Ctrl+Shift+O'; enabled: !exportPanel.opened && !cropping; onActivated: studio.browse('folder') }
    Shortcut { sequence: 'Ctrl+S'; enabled: !exportPanel.opened && !cropping; onActivated: win.openExport() }
    Shortcut { sequence: 'Ctrl+Shift+S'; enabled: !exportPanel.opened && !cropping; onActivated: win.openExport() }
    Shortcut { sequence: 'Ctrl+Z'; enabled: !exportPanel.opened && !cropping; onActivated: studio.action('undo') }
    Shortcut { sequence: 'Ctrl+Y'; enabled: !exportPanel.opened && !cropping; onActivated: studio.action('redo') }
    Shortcut { sequence: 'Left'; enabled: !exportPanel.opened && !cropping; onActivated: win.step(-1) }
    Shortcut { sequence: 'Right'; enabled: !exportPanel.opened && !cropping; onActivated: win.step(1) }
    Shortcut { sequence: 'Space'; enabled: !exportPanel.opened && !cropping; onActivated: s.count > 1 ? studio.play() : win.step(1) }
    Shortcut { sequence: 'P'; enabled: !exportPanel.opened && !cropping; onActivated: studio.play() }
    Shortcut { sequence: ','; enabled: !exportPanel.opened && !cropping; onActivated: studio.seek(s.frame-1) }
    Shortcut { sequence: '.'; enabled: !exportPanel.opened && !cropping; onActivated: studio.seek(s.frame+1) }
    Shortcut { sequence: 'Home'; enabled: !exportPanel.opened && !cropping; onActivated: studio.seek(0) }
    Shortcut { sequence: 'End'; enabled: !exportPanel.opened && !cropping; onActivated: studio.seek(s.count-1) }
    Shortcut { sequence: 'Tab'; enabled: !exportPanel.opened && !cropping && position >= 0; onActivated: clean = !clean }
    Shortcut { sequence: 'E'; enabled: !exportPanel.opened && !cropping && loaded; onActivated: win.toggleDevelop() }
    Shortcut { sequence: 'Shift+F'; enabled: !exportPanel.opened && !cropping && loaded; onActivated: win.toggleFilm() }
    Shortcut { sequence: 'F'; enabled: !exportPanel.opened && !cropping; onActivated: view.fit() }
    Shortcut { sequence: '1'; enabled: !exportPanel.opened && !cropping; onActivated: view.actual() }
    Shortcut { sequence: 'C'; enabled: !exportPanel.opened && !cropping && editable; onActivated: studio.action('compare') }
    Shortcut { sequence: 'R'; enabled: !exportPanel.opened && !cropping && editable; onActivated: win.startCrop() }
    Shortcut { sequences: ['Return','Enter']; enabled: !exportPanel.opened && cropping; onActivated: win.applyCrop() }
    Shortcut { sequence: 'F11'; enabled: !exportPanel.opened; onActivated: visibility = visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen }
    Shortcut { sequence: 'Escape'; onActivated: { if (exportPanel.opened) { exportPanel.close(); return } if (scopeDock.opened) { scopeDock.close(); return } if (cropping) { studio.cancelCrop(); return } clean = false; if (visibility === Window.FullScreen) visibility = Window.Windowed } }

    component Label: Text {
        color: tone.ink; font.pixelSize: tone.typeSize('ui', win.width); font.family: tone.fontUi
        elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText
    }
    component Btn: UiButton {
        id: btn
        property bool flat: false
        ghost: flat
        compact: true
        Component.onCompleted: if (!objectName) objectName = label
    }
    component Line: Rectangle { width: parent.width; height: 1; color: win.rule }
    component Heading: Item {
        property string label
        property string detail
        width: parent.width; height: 34
        Label { anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; text: parent.label; font.weight: Font.DemiBold; font.pixelSize: tone.typeSize('ui', win.width) + 1 }
        Label { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: parent.detail; color: win.muted; font.pixelSize: tone.typeSize('caption', win.width) }
    }
    component Thumb: Image {
        sourceSize.width: 180; sourceSize.height: 140; asynchronous: true; autoTransform: true; fillMode: Image.PreserveAspectFit
    }
    Rectangle {
        id: top; objectName: 'topBar'; enabled: !win.cropping
        width: parent.width; height: clean ? 0 : 44; clip: true; color: tone.surfaceChrome
        visible: height > 0
        Behavior on color { enabled: motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 12; spacing: 6
            Label {
                id: brandLabel
                opacity: motion ? win.launch : 1
                scale: motion ? .96 + .04 * win.launch : 1
                text: 'Prism'; font.family: tone.fontDisplay; font.pixelSize: tone.typeSize('title', win.width)
                font.weight: Font.DemiBold; Layout.rightMargin: 8
            }
            Btn { objectName: 'navWorkbench'; label: '工作台'; flat: true; active: win.page === 'workbench'; onClicked: win.showPage('workbench') }
            Btn { objectName: 'navLibrary'; label: '图库'; flat: true; active: win.page === 'library'; onClicked: win.showPage('library') }
            Btn { objectName: 'developToggle'; label: '调整'; flat: true; active: win.page === 'adjust'; onClicked: win.showPage('adjust') }
            Btn { objectName: 'filmToggle'; label: '胶片'; flat: true; active: win.page === 'film'; onClicked: win.showPage('film') }
            Btn { objectName: 'workspaces'; label: '工具'; icon: 'grid-2x2'; flat: true; active: hub.opened; compact: true; onClicked: hub.toggle() }
            Item { Layout.fillWidth: true }
            Label {
                visible: win.page !== 'workbench' && loaded; Layout.minimumWidth: 0; Layout.maximumWidth: 220
                text: s.name; color: tone.muted; elide: Text.ElideMiddle
            }
            Btn { label: '打开'; icon: 'image'; flat: true; visible: win.width >= 980; compact: true; onClicked: studio.browse('open') }
            Btn { label: '文件夹'; icon: 'folder-open'; flat: true; visible: win.width >= 1100; compact: true; onClicked: studio.browse('folder') }
            Btn { id: exportKey; objectName: 'exportTop'; label: s.count > 1 ? '导出帧' : '导出'; icon: 'upload'; primary: true; visible: working && win.page !== 'workbench'; enabled: editable; compact: true; onClicked: win.openExport() }
            Btn { objectName: '光线'; label: '光线'; icon: 'sliders-horizontal'; flat: true; visible: working && win.page !== 'workbench'; enabled: loaded; active: scopeDock.opened; compact: true; onClicked: scopeDock.toggle() }
            Btn { id: settingsKey; objectName: 'settingsKey'; label: '设置'; icon: 'settings'; flat: true; compact: true; onClicked: win.openSettings() }
            Btn { objectName: 'themeToggle'; label: compact ? '' : (tone.silver ? '石墨' : '钛银'); icon: tone.silver ? 'moon' : 'sun'; flat: true; compact: true; onClicked: studio.action('theme') }
        }
        Line { anchors.bottom: parent.bottom }
    }
    Workbench {
        id: workbench; objectName: 'workbench'
        anchors.top: top.bottom; anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        opacity: win.page === 'workbench' && !win.clean ? 1 : 0
        visible: opacity > .001
        z: 30
        Behavior on opacity { enabled: win.motion; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        stage: false
        onOpenFile: studio.browse('open')
        onOpenFolder: studio.browse('folder')
        onContinueWork: { if (win.loaded) win.showPage('adjust'); else studio.browse('open') }
        onExportWork: win.openExport()
    }

    Rectangle {
        id: leftPane
        anchors.top: top.bottom; anchors.bottom: parent.bottom; anchors.left: parent.left
        width: cropping ? 0 : showFilm ? (compact ? 190 : win.width >= 1350 ? 298 : 254) : working && library && !(compact && edit) ? (win.width < 1180 ? 194 : 224) : 0
        visible: width > 0; clip: true; color: win.panel
        Behavior on color { enabled: win.motion; ColorAnimation { duration: 150; easing.type: Easing.OutCubic } }
        LabStocks {
            id: rack; objectName: 'filmRack'; visible: win.showFilm; enabled: win.editable
            x: 10; y: 6; width: Math.max(170,parent.width-20); height: parent.height-y
            sheet: win.sheetMode; motion: win.motion; dataState: win.s
            onSwitchMode: samples => { if (samples && sheet) win.requestSheet(); else win.sheetMode = samples }
        }
        Column {
            visible: !win.filmMode
            x: 13; width: Math.max(168, parent.width - 26)
            Heading { label: '选片'; detail: (win.position + 1) + '  /  ' + files.count }
            ListView {
                id: files
                width: parent.width; height: Math.max(108, leftPane.height - history.height - 220)
                clip: true; spacing: 3; boundsBehavior: Flickable.StopAtBounds
                model: studio.album; currentIndex: win.position; highlightMoveDuration: motion ? 120 : 0
                delegate: Rectangle {
                    id: fileRow
                    required property int index
                    required property string modelData
                    width: files.width; height: 50; radius: tone.radius
                    color: ListView.isCurrentItem ? tone.selected : fileHit.containsMouse ? tone.hover : 'transparent'
                    Thumb { x: 6; y: 5; width: 50; height: 40; source: fileRow.modelData }
                    Label {
                        x: 65; width: parent.width - 72; height: parent.height; elide: Text.ElideMiddle
                        text: decodeURIComponent(fileRow.modelData.split('/').pop()); color: fileRow.ListView.isCurrentItem ? win.accent : tone.ink
                    }
                    MouseArea { id: fileHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (fileRow.index !== win.position) studio.go(fileRow.index) }
                }
            }
            Item { width: 1; height: 10 }
            Line {}
            Heading { label: '预设'; detail: 'LOOKS' }
            Grid {
                width: parent.width; columns: 2; spacing: 6; enabled: editable
                Repeater {
                    model: ['自然','暖阳','冷调','黑白']
                    delegate: Btn {
                        id: look
                        required property int index
                        required property string modelData
                        width: (parent.width - 6) / 2; height: 26; label: '   ' + modelData
                        Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 16; radius: 2; color: [win.accent,'#e8b382','#91b4de','#d3d5d5'][look.index] }
                        onClicked: studio.preset(index)
                    }
                }
            }
            Item { width: 1; height: 14 }
            Line {}
            Heading { label: '历史记录'; detail: String(history.count) }
            ListView {
                id: history
                width: parent.width; height: Math.min(182, Math.round(leftPane.height * .24)); clip: true
                model: s.history || []; boundsBehavior: Flickable.StopAtBounds
                onCountChanged: Qt.callLater(positionViewAtEnd)
                Label { visible: !history.count; text: '暂无调整'; color: win.muted }
                delegate: Rectangle {
                    id: record
                    required property int index
                    required property string modelData
                    width: history.width; height: 29; radius: tone.radius; color: recHit.containsMouse ? tone.hover : 'transparent'
                    Label { x: 4; height: parent.height; text: String(record.index + 1).padStart(2,'0'); color: win.muted; font.pixelSize: 10 }
                    Label { x: 29; width: parent.width - 34; height: parent.height; text: record.modelData; color: record.index === history.count-1 ? win.accent : tone.ink }
                    MouseArea { id: recHit; enabled: editable; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: studio.restore(record.index) }
                }
            }
        }
    }

    Item {
        id: view; objectName: 'viewport'
        anchors.top: top.bottom; anchors.bottom: dock.top; anchors.left: leftPane.right; anchors.right: inspector.left
        clip: true; visible: position >= 0
        property real factor: 1
        property real zoom: factor
        property real fitRatio: Math.min(Math.max(1,width - (clean ? 0 : 36))/Math.max(1,s.width), Math.max(1,height - (clean ? 0 : 36))/Math.max(1,s.height), cropping ? Infinity : 1)
        property real dx: 0; property real dy: 0
        function fit() { factor = 1; dx = dy = 0 }
        function actual() { if (!loaded) return; factor = 1/fitRatio; dx = dy = 0; studio.action('full') }
        function bound(v,cap) { return Math.max(-Math.max(0,cap),Math.min(v,Math.max(0,cap))) }
        function move(x,y) { dx = bound(x,(s.width*fitRatio*factor-width)/2); dy = bound(y,(s.height*fitRatio*factor-height)/2) }
        function magnify(f,x,y) {
            if (!loaded) return
            let old = factor; factor = Math.max(.15,Math.min(Math.max(12,4/fitRatio),factor*f))
            let r = factor/old; move(dx*r+(1-r)*(x-width/2),dy*r+(1-r)*(y-height/2))
            if (factor > 1.8 && Math.max(s.width,s.height) > 3000) studio.action('full')
        }
        Behavior on zoom { enabled: motion; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
        Image {
            id: photo; objectName: 'photo'
            width: s.width*view.fitRatio*view.zoom; height: s.height*view.fitRatio*view.zoom
            x: (view.width-width)/2+view.dx; y: (view.height-height)/2+view.dy
            source: s.serial ? 'image://photo/'+s.serial : ''; cache: false; smooth: true; visible: loaded
            LabSplit {
                anchors.fill: parent; viewport: view; ratio: win.splitRatio
                visible: !win.cropping && win.splitMode && !win.s.comparing && !win.clean && !!original
                original: win.s.splitSource || ''
                onDragged: fraction => win.splitRatio = fraction
            }
            DevelopCrop {
                id: crop; anchors.fill: parent; visible: win.cropping && !win.s.busy
                sourceW: win.s.width; sourceH: win.s.height
            }
        }
        Label { anchors.centerIn: parent; visible: !loaded; text: s.busy ? '正在解码…' : '无法显示，按方向键切换文件'; color: win.muted }
        MouseArea {
            z: -1; enabled: !win.cropping; anchors.fill: parent; property real ax; property real ay; cursorShape: pressed ? Qt.ClosedHandCursor : Qt.ArrowCursor
            onPressed: m => { ax = m.x-view.dx; ay = m.y-view.dy }
            onPositionChanged: m => { if (pressed) view.move(m.x-ax,m.y-ay) }
            onDoubleClicked: view.factor === 1 ? view.actual() : view.fit()
            onWheel: e => view.magnify(Math.pow(1.18,e.angleDelta.y/120),e.x,e.y)
        }
        Btn { visible: s.clipping && !win.cropping; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12; primary:true; label:'剪切警告  J';onClicked:studio.action('clipping') }
        ScopeDrawer { id: scopeDock; objectName: 'lightScope'; anchors.fill: parent; z: 8 }
        Btn { x: 12; y: 12; visible: s.comparing && !clean && !cropping; primary: true; label: '原片  ·  返回显影'; onClicked: studio.action('compare') }
    }
    Rectangle {
        id: dock; enabled: !win.cropping
        anchors.left: leftPane.right; anchors.right: inspector.left; anchors.bottom: player.top
        height: working && !cropping ? 38 : 0; clip: true; color: tone.chrome
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 9; anchors.rightMargin: 9; spacing: 2; enabled: editable
            Btn { label: '‹'; flat: true; onClicked: win.step(-1) }
            Btn { label: '›'; flat: true; onClicked: win.step(1) }
            Row {
                id: stars; visible: dock.width >= 456
                property int preview: -1
                Repeater {
                    model: 5
                    delegate: Label {
                        id: star
                        required property int index
                        text: '★'; font.pixelSize: 16; width: 20; height: 30; horizontalAlignment: Text.AlignHCenter
                        color: index < (stars.preview >= 0 ? stars.preview : s.rating) ? win.accent : tone.track
                        Behavior on color { enabled: win.motion; ColorAnimation { duration: tone.motionQuick; easing.type: Easing.OutCubic } }
                        MouseArea {
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onEntered: stars.preview = star.index + 1
                            onExited: stars.preview = -1
                            onClicked: { studio.rate(s.rating === star.index+1 ? 0 : star.index+1); stars.preview = -1 }
                        }
                    }
                }
            }
            Label { Layout.fillWidth: true; Layout.minimumWidth: 0; text: dock.width >= 590 ? s.info : ''; color: win.muted; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 11 }
            Btn { objectName: 'splitToggle'; label: '分割'; active: splitMode && !s.comparing; enabled: !!s.splitSource; onClicked: win.toggleSplit() }
            Btn { label: s.comparing ? '显影' : '原片'; active: s.comparing; onClicked: studio.action('compare') }
            Btn { visible: dock.width >= 338; label: '−'; flat: true; onClicked: view.magnify(.8,view.width/2,view.height/2) }
            Btn { label: Math.round(view.fitRatio*view.zoom*100)+'%'; flat: true; onClicked: view.fit() }
            Btn { visible: dock.width >= 338; label: '+'; flat: true; onClicked: view.magnify(1.25,view.width/2,view.height/2) }
            Btn { label: '1:1'; onClicked: view.actual() }
        }
    }

    component Adjust: Item {
        id: slider
        required property int key
        required property string caption
        required property real amount
        property bool isFilm: false
        readonly property real resetValue: isFilm && key === 9 ? 50 : (isFilm ? key === 1 : key === 4) ? 100 : 0
        function commit(v) {
            if (isFilm) studio.filmSet(key,v)
            else studio.change(key,v)
        }
        property real low: isFilm ? 0 : key === 0 ? -5 : key === 4 ? 0 : -100
        property real high: key === 0 ? 5 : 100
        property real current: drag.pressed ? drag.draft : amount
        property bool chroma: key === 5 || key === 6
        width: parent.width; height: 34
        Label {
            width: slider.isFilm ? 55 : 65; height: parent.height; text: slider.caption; color: drag.containsMouse ? win.accent : tone.ink
            Behavior on color { enabled: win.motion; ColorAnimation { duration: tone.motionQuick; easing.type: Easing.OutCubic } }
        }
        Item {
            objectName: (slider.isFilm ? 'filmTrack' : 'adjustTrack')+slider.key
            anchors.left: parent.left; anchors.leftMargin: slider.isFilm ? 62 : 72; anchors.right: parent.right; anchors.rightMargin: 47; height: parent.height
            Rectangle {
                id: track
                anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 3; radius: 1.5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: slider.key === 5 ? '#78adf9' : slider.key === 6 ? '#77c495' : tone.track }
                    GradientStop { position: .5; color: slider.chroma ? '#a3a4a4' : tone.track }
                    GradientStop { position: 1; color: slider.key === 5 ? '#edb271' : slider.key === 6 ? '#d387cf' : tone.track }
                }
                readonly property real center: -slider.low/(slider.high-slider.low)*width
                readonly property real point: (slider.current-slider.low)/(slider.high-slider.low)*width
                Rectangle { x: Math.min(track.center,track.point); width: Math.abs(track.point-track.center); height: 3; color: win.accent; visible: !slider.chroma }
                Repeater {
                    model: 11
                    delegate: Rectangle {
                        required property int index
                        x: Math.round(track.width*index/10); y: 5; width: 1; height: index%5 ? 2 : 4; color: tone.track
                    }
                }
                Rectangle {
                    x: track.point-width/2; anchors.verticalCenter: parent.verticalCenter; width: 8; height: drag.containsMouse ? 17 : 14; radius: 2; color: drag.pressed ? win.accent : tone.ink; border.color: tone.surfaceCanvas
                    Behavior on height { enabled: win.motion; NumberAnimation { duration: tone.motionQuick; easing.type: Easing.OutCubic } }
                    Behavior on color { enabled: win.motion; ColorAnimation { duration: tone.motionQuick; easing.type: Easing.OutCubic } }
                }
            }
            MouseArea {
                id: drag
                anchors.fill: parent; anchors.leftMargin: -6; anchors.rightMargin: -6; hoverEnabled: true; preventStealing: true; cursorShape: Qt.SizeHorCursor
                property real draft
                function setAt(x) {
                    let value = slider.low + Math.min(1,Math.max(0,(x-6)/track.width))*(slider.high-slider.low)
                    draft = slider.key === 0 ? Math.round(value*100)/100 : Math.round(value)
                }
                onPressed: m => setAt(m.x)
                onPositionChanged: m => { if (pressed) setAt(m.x) }
                onReleased: slider.commit(draft)
                onWheel: e => {
                    if (drag.pressed || !e.angleDelta.y) return
                    const delta = (e.angleDelta.y > 0 ? 1 : -1)*(slider.key === 0 ? .01 : 1)
                    slider.commit(Math.max(slider.low,Math.min(slider.high,Math.round((slider.amount+delta)*100)/100)))
                }
            }
        }
        Label {
            objectName: (slider.isFilm ? 'filmValue' : 'adjustValue')+slider.key
            font.family: tone.fontData; anchors.right: parent.right; width: 42; height: parent.height; horizontalAlignment: Text.AlignRight
            text: (slider.current > 0 && slider.low < 0 ? '+' : '') + slider.current.toFixed(slider.key === 0 ? 2 : 0)
            color: slider.current !== slider.resetValue ? win.accent : win.muted
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onDoubleClicked: slider.commit(slider.resetValue) }
        }
    }
    component Group: Column {
        id: group
        required property string title
        required property var rows
        property bool expanded: true
        width: parent.width
        Line {}
        Heading {
            label: group.title; detail: group.expanded ? '−' : '+'
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: group.expanded = !group.expanded }
        }
        Repeater {
            model: group.rows
            delegate: Adjust {
                required property var modelData
                visible: group.expanded
                key: modelData[0]; caption: modelData[1]; amount: Number(win.s[modelData[2]] || 0)
            }
        }
        Item { width: 1; height: 9; visible: group.expanded }
    }
    Rectangle {
        id: inspector
        anchors.right: parent.right; anchors.top: top.bottom; anchors.bottom: parent.bottom
        width: working && (edit || filmMode) ? (compact ? 260 : win.width >= 1350 ? 310 : 286) : 0
        clip: true; visible: width > 0; color: win.panel
        Behavior on color { enabled: win.motion; ColorAnimation { duration: 150; easing.type: Easing.OutCubic } }
        Row {
            x: 14; y: 10; spacing: 5; enabled: editable; visible: !win.cropping
            Btn { label: '撤销'; enabled: s.undo; onClicked: studio.action('undo') }
            Btn { label: '重做'; enabled: s.redo; onClicked: studio.action('redo') }
            Btn { label: '重置'; onClicked: studio.action('reset') }
            Btn { label: '原片'; active: s.comparing; onClicked: studio.action('compare') }
        }
        Column {
            visible: win.cropping; x: 14; y: 10; width: Math.max(260,parent.width)-28; spacing: 9
            Heading { label: '裁切'; detail: 'CROP   /   R' }
            Line {}
            Label { text: '画幅比例'; height: 22; color: win.muted }
            Grid {
                width: parent.width; columns: 2; spacing: 5; enabled: !win.s.busy
                Repeater {
                    model: crop.labels
                    delegate: Btn {
                        required property int index
                        required property string modelData
                        objectName: 'cropRatio'+index; label: modelData; active: index===crop.preset
                        width: (parent.width-5)/2; height: 29; onClicked: crop.select(index)
                    }
                }
            }
            Line {}
            Label {
                font.family: tone.fontData; font.pixelSize: 16; color: win.accent; height: 24
                text: win.s.busy ? '…' : Math.round(crop.box.width*win.s.width)+' × '+Math.round(crop.box.height*win.s.height)+' px'
            }
            Label { text: '拖动边角缩放，拖动框内移动'; color: win.muted }
            Btn { objectName: 'cropReset'; width: parent.width; label: '重置为全图'; onClicked: crop.restore([0,0,1,1]) }
            Row {
                width: parent.width; spacing: 6
                Btn { objectName: 'cropCancel'; width: (parent.width-6)/2; height: 32; label: '取消   Esc'; onClicked: studio.cancelCrop() }
                Btn { objectName: 'cropApply'; width: (parent.width-6)/2; height: 32; enabled: win.loaded && !win.s.busy; primary: true; label: '确认   Enter'; onClicked: win.applyCrop() }
            }
        }
        Flickable {
            id: process; objectName: 'filmControls'; visible: win.showFilm
            y: 46; width: Math.max(260,parent.width); height: parent.height-y
            contentHeight: settings.height+12; boundsBehavior: Flickable.StopAtBounds; clip: true
            Column {
                id: settings; x: 14; width: process.width-28; enabled: win.editable
                Line {}
                Heading { label: '胶片显影'; detail: 'FILM   /   '+String(win.recipe[0]).padStart(2,'0') }
                RowLayout {
                    width: parent.width; spacing: 5
                    Label { Layout.fillWidth: true; Layout.minimumWidth: 0; text: win.recipe[0] ? (win.s.filmNames || [])[win.recipe[0]-1] || '' : '未应用胶片'; color: win.accent; font.bold: true }
                    Btn { objectName: 'filmBypass'; active: !win.recipe[0]; label: active ? '启用' : '旁路'; onClicked: studio.filmSet(0,win.recipe[0] ? 0 : win.lastStock) }
                }
                Item { width: 1; height: 10 }
                Row {
                    width: parent.width; spacing: 4
                    Label { text: '画幅'; width: 54; height: 26 }
                    Repeater {
                        model: ['135','120','4×5']
                        delegate: Btn {
                            required property int index
                            required property string modelData
                            objectName: 'filmFormat'+index; label: modelData; width: (parent.width-66)/3
                            active: win.recipe[7] === index; onClicked: studio.filmSet(7,index)
                        }
                    }
                }
                Adjust { isFilm: true; key: 1; caption: '强度'; amount: win.recipe[key] }
                Adjust { isFilm: true; key: 8; caption: '迫冲'; low: -2; high: 2; amount: win.recipe[key] }
                Line {}
                Adjust { isFilm: true; key: 2; caption: '颗粒'; amount: win.recipe[key] }
                Adjust { isFilm: true; key: 9; caption: '颗粒尺寸'; amount: win.recipe[key] }
                Adjust { isFilm: true; key: 10; caption: '彩色颗粒'; amount: win.recipe[key] }
                Line {}
                Adjust { isFilm: true; key: 3; caption: '光晕'; amount: win.recipe[key] }
                Adjust { isFilm: true; key: 4; caption: '柔光'; amount: win.recipe[key] }
                Row {
                    width: parent.width; spacing: 4
                    Repeater {
                        model: ['黑柔','白柔']
                        delegate: Btn {
                            required property int index
                            required property string modelData
                            objectName: 'filmSoft'+index; label: modelData; width: (parent.width-4)/2
                            active: win.recipe[5] === index; onClicked: studio.filmSet(5,index)
                        }
                    }
                }
                Heading { label: '相纸'; detail: 'PAPER' }
                Row {
                    width: parent.width; spacing: 4
                    Repeater {
                        model: ['中性','暖调','冷调','硬调']
                        delegate: Btn {
                            required property int index
                            required property string modelData
                            objectName: 'filmPaper'+index; label: modelData; width: (parent.width-12)/4
                            active: win.recipe[6] === index; onClicked: studio.filmSet(6,index)
                        }
                    }
                }
                Adjust { isFilm: true; key: 11; caption: '相纸反差'; low: -100; high: 100; amount: win.recipe[key] }
                Line {}
                Heading { label: '胶片配方'; detail: 'RECIPE' }
                Row {
                    width: parent.width; spacing: 4
                    Btn { objectName: 'filmSave'; label: '保存配方'; width: (parent.width-4)/2; onClicked: studio.filmFile('save') }
                    Btn { objectName: 'filmLoad'; label: '载入配方'; width: (parent.width-4)/2; onClicked: studio.filmFile('load') }
                }
                Item { width: 1; height: 6 }
                Row {
                    width: parent.width; spacing: 4
                    Btn { objectName: 'filmBatch'; label: '批量套用'; primary: true; width: (parent.width-4)/2; enabled: !!win.recipe[0] && !win.s.busy; onClicked: studio.batchFilm() }
                    Btn { objectName: 'filmUndoBatch'; label: '撤销批次'; width: (parent.width-4)/2; enabled: !!win.s.canUndoBatch && !win.s.busy; onClicked: studio.undoBatch() }
                }
                Label { height: 36; text: '滚轮微调  ·  双击数值复位'; font.pixelSize: 11; color: win.muted }
            }
        }
        Rectangle {
            visible: !win.cropping && !win.filmMode; x: 14; y: 46; width: Math.max(260,parent.width)-28; height: 32; radius: tone.radius; color: tone.field
            Row {
                anchors.fill: parent; anchors.margins: 3; spacing: 2
                Repeater {
                    model: ['基础','曲线','HSL','色轮']
                    delegate: Btn {
                        required property int index
                        required property string modelData
                        objectName: 'developTab'+index; label: modelData; flat: true; active: win.developTool === index
                        width: (parent.width-6)/4; height: parent.height
                        onClicked: win.developTool = index
                    }
                }
            }
        }
        Flickable {
            id: scroll; objectName: 'developScroll'; visible: !win.cropping && !win.filmMode
            y: 92; width: Math.max(260,parent.width); height: parent.height-y; contentHeight: tools.height+18; clip: true; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: tools
                x: 15; width: scroll.width-30; enabled: editable
                Line {}
                DevelopPortrait { width: parent.width; visible: win.developTool===0; dataState: win.s; onRequestCrop: win.startCrop() }
                Heading { label: '直方图'; detail: 'R   G   B' }
                Canvas {
                    width: parent.width; height: win.height < 680 ? 74 : 100
                    property var channels: win.s.rgb || []
                    onChannelsChanged: requestPaint()
                    onWidthChanged: requestPaint()
                    onPaint: {
                        let c = getContext('2d'); c.globalCompositeOperation = 'source-over'; c.fillStyle = tone.surfaceField; c.fillRect(0,0,width,height)
                        c.fillStyle = tone.hairline
                        for (let g=1;g<4;g++) { c.fillRect(Math.round(width*g/4),0,1,height); c.fillRect(0,Math.round(height*g/4),width,1) }
                        if (channels.length !== 3) return
                        let peak = 1
                        for (let bins of channels) for (let v of bins) peak = Math.max(peak,v)
                        c.globalCompositeOperation = 'lighter'
                        for (let k=0;k<3;k++) {
                            let bins = channels[k]; c.beginPath(); c.moveTo(0,height)
                            for (let i=0;i<bins.length;i++) {
                                let y = height - Math.sqrt(bins[i]/peak)*(height-5)
                                c.lineTo(i*width/64,y); c.lineTo((i+1)*width/64,y)
                            }
                            c.lineTo(width,height); c.closePath(); c.fillStyle = ['#983537','#298858','#294697'][k]; c.fill()
                        }
                    }
                }
                Label { width: parent.width; height: 31; text: s.info; color: win.muted; font.pixelSize: 11 }
                Rectangle {
                    visible: win.s.raw; width: parent.width; height: 76; radius: tone.radius; color: tone.selected
                    Column {
                        anchors.fill: parent; anchors.margins: 9; spacing: 3
                        Label { text: (win.s.whiteBalance === '已显影 TIFF' ? 'TIFF' : 'RAW') + '    /    16 bit  →  Float32'; color: win.accent; font.bold: true }
                        Label { text: win.s.whiteBalance + '   ·   sRGB'; color: tone.ink; font.pixelSize: 12 }
                        Label { width: parent.width; text: win.s.camera || '导出支持 16 位 TIFF'; color: tone.muted; font.pixelSize: 11; elide: Text.ElideRight }
                    }
                }
                DevelopGrade {
                    width: parent.width; visible: win.developTool !== 0
                    tool: win.developTool; grade: win.s.grade || []
                }
                Column {
                    width: parent.width; visible: win.developTool === 0
                    Group { title: '白平衡'; rows: [[5,'色温','temp'],[6,'色调','tint']] }
                    Group { title: '光线'; rows: [[0,'曝光 EV','ev'],[1,'对比度','contrast'],[7,'高光','highlights'],[8,'阴影','shadows'],[9,'白场','whites'],[10,'黑场','blacks']] }
                    Group { title: '色彩'; rows: [[11,'自然饱和度','vibrance'],[2,'饱和度','saturation']] }
                    Line {}
                    Heading { label: '3D LUT'; detail: '.cube' }
                    Label { visible: !!s.lut; width: parent.width; height: 24; elide: Text.ElideMiddle; color: win.accent; text: s.lut }
                    Adjust { visible: !!s.lut; key: 4; caption: '强度'; amount: s.strength }
                    Row {
                        spacing: 6
                        Btn { objectName: 'lutManager'; label: '预览管理'; active: true; onClicked: studio.browse('manager') }
                        Btn { label: '载入 LUT'; onClicked: studio.browse('lut') }
                        Btn { label: '移除'; enabled: !!s.lut; onClicked: studio.action('clear') }
                    }
                    Label { height: 38; text: '双击数值可复位'; color: win.muted; font.pixelSize: 11 }
                }
            }
            Rectangle { parent: scroll; x: scroll.width-4; y: scroll.visibleArea.yPosition*scroll.height; width: 3; height: scroll.visibleArea.heightRatio*scroll.height; visible: scroll.contentHeight > scroll.height; color: tone.track; radius: 1 }
        }
    }
    Rectangle {
        id: player; enabled: !win.cropping
        anchors.bottom: tray.top; anchors.left: leftPane.right; anchors.right: inspector.left
        height: s.count > 1 && working && !cropping ? 40 : 0; clip: true; color: tone.chrome
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; spacing: 6
            Btn { label: player.width < 420 ? '‹' : '上一帧'; onClicked: studio.seek(s.frame-1) }
            Btn { primary: true; label: s.playing ? '暂停' : '播放'; onClicked: studio.play() }
            Btn { label: player.width < 420 ? '›' : '下一帧'; onClicked: studio.seek(s.frame+1) }
            Rail { Layout.fillWidth: true; high: s.count-1; value: s.frame; live: true; onCommit: amount => studio.seek(Math.round(amount)) }
            Label { text: (s.frame+1)+' / '+s.count }
            Btn { label: s.speed+'×'; onClicked: studio.action('speed') }
        }
    }
    Rectangle {
        id: tray; enabled: !win.cropping
        anchors.bottom: parent.bottom; anchors.left: leftPane.right; anchors.right: inspector.left
        height: strip && working && !cropping ? (win.height < 680 ? 76 : 98) : 0; clip: true; color: tone.chrome
        Behavior on height { enabled: motion; NumberAnimation { duration: 165; easing.type: Easing.OutCubic } }
        Line {}
        ListView {
            id: film
            anchors.fill: parent; anchors.margins: 9; spacing: 6; orientation: ListView.Horizontal; model: studio.album; currentIndex: win.position
            highlightMoveDuration: motion ? 150 : 0; boundsBehavior: Flickable.StopAtBounds
            delegate: Rectangle {
                id: frameThumb
                required property int index
                required property string modelData
                width: win.height < 680 ? 78 : 104; height: Math.max(0,film.height); radius: tone.radius
                color: ListView.isCurrentItem ? tone.selected : thumb.containsMouse ? tone.hover : tone.field
                border.color: ListView.isCurrentItem ? win.accent : 'transparent'
                Thumb { anchors.fill: parent; anchors.margins: 5; source: frameThumb.modelData }
                MouseArea { id: thumb; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (frameThumb.index !== win.position) studio.go(frameThumb.index) }
            }
        }
    }
    DropArea { enabled: !win.cropping; anchors.fill: parent; onDropped: d => { if (d.hasUrls) studio.drop(d.urls[0]) } }
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter; y: shown ? 66 : 44; property bool shown: message !== '' || s.exporting
        opacity: shown ? 1 : 0; width: Math.min(win.width-40,note.implicitWidth+40); height: 36; radius: tone.radius; color: tone.selected; border.color: tone.rule
        Label { id: note; anchors.centerIn: parent; text: s.exporting ? '正在导出…' : message; color: tone.ink; width: Math.min(implicitWidth,win.width-80) }
        Behavior on y { enabled: motion; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        Behavior on opacity { enabled: motion; NumberAnimation { duration: 150 } }
    }
    Workspaces { id: hub; anchors.fill: parent; enabled: !win.cropping && !exportPanel.opened; onPrepare: { if (win.s.playing) studio.play(); scopeDock.close() } }
    ExportDrawer { id: exportPanel; objectName: 'exportPanel'; anchors.fill: parent; z: 1000 }
    Rectangle {
        objectName: 'launchVeil'; anchors.fill: parent; color: tone.base; z: 6000
        opacity: 1 - win.launch; visible: opacity > .001
    }
    Shortcut { sequence: 'Ctrl+,'; enabled: !exportPanel.opened; onActivated: win.openSettings() }
}
