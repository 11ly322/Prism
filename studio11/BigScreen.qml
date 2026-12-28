pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window

Window {
    id: win
    objectName: 'bigScreen'
    visible: true
    width: 1280; height: 800
    minimumWidth: 800; minimumHeight: 540
    color: tone.base
    Behavior on color { enabled: !!win.s.motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
    title: (boardActive ? boardName + '  —  ' : s.ready ? s.name + '  —  ' : '') + 'Prism 11 BigScreen'

    readonly property var s: studio.state
    readonly property var album: studio.album
    LabPalette { id: tone }

    // One page state drives the whole window: workbench / present / board.
    property string page: 'workbench'
    property string board: ''
    property string lastBoard: 'white'
    readonly property bool boardActive: board !== ''
    property int whitePage: 1
    property int blackPage: 1
    property int whiteCount: 1
    property int blackCount: 1
    readonly property int boardPage: board === 'white' ? whitePage : blackPage
    readonly property int pages: board === 'white' ? whiteCount : blackCount
    readonly property string boardName: (board === 'white' ? '白板' : '黑板') + '  ·  ' + boardPage + ' / ' + pages

    readonly property bool ready: boardActive || s.ready
    readonly property bool full: visibility === Window.FullScreen
    readonly property bool animated: !boardActive && s.count > 1
    readonly property bool silver: tone.silver
    readonly property int topHeight: 52
    readonly property int keyHeight: 36

    property bool gallery: false
    property bool controls: true
    property bool slideshow: false
    property int seconds: 5
    property string tool: 'pan'
    property string message: ''
    property int previousVisibility: Window.Windowed
    property string seenAsset: ''
    property bool seenReady: false
    property color photoInk: '#80ffcc'

    // An image or folder opened from outside the workbench lands in the
    // presentation. Explicit navigation back to the workbench stays there.
    function syncLanding() {
        const asset = s.asset || ''
        if (page === 'workbench' && s.ready && !s.busy && (asset !== seenAsset || !seenReady)) {
            page = 'present'
            wake()
        }
        seenAsset = asset
        seenReady = !!s.ready
    }
    function openSettings() {
        pausePresentation(); wake(); exportPanel.openFrom(settingsKey, 'settings')
    }
    function openExport() {
        pausePresentation(); wake(); exportPanel.openFrom(exportKey, 'export')
    }
    function wake() { controls = true; idleTimer.restart() }
    function hint(text) { message = text; dismiss.restart() }
    function pausePresentation() {
        slideshow = false
        if (s.playing) studio.play()
    }
    function switchBoard(next) {
        if (!next) {
            if (!boardActive) { if (page === 'board') page = 'present'; return }
            pausePresentation()
            gallery = false
            board = ''
            if (page === 'board') page = 'present'
            stage.ink = photoInk
            chooseTool('pan')
            wake()
            return
        }
        if (next !== 'white' && next !== 'black') return
        if (next === board && page === 'board') { wake(); return }
        pausePresentation()
        gallery = false
        if (!boardActive) photoInk = stage.ink
        board = next
        lastBoard = next
        page = 'board'
        stage.ink = next === 'white' ? '#21458d' : '#80ffcc'
        chooseTool('pen')
        wake()
    }
    function showPage(next) {
        if (next === page) return
        if (next === 'workbench') {
            pausePresentation()
            gallery = false
            if (boardActive) { board = ''; stage.ink = photoInk; chooseTool('pan') }
            page = 'workbench'
            wake()
        } else if (next === 'present') {
            pausePresentation()
            if (boardActive) { board = ''; stage.ink = photoInk; chooseTool('pan') }
            gallery = false
            page = 'present'
            wake()
        } else if (next === 'board') {
            switchBoard(lastBoard === 'black' ? 'black' : 'white')
        }
    }
    function resumeWork() {
        if (boardActive) { page = 'board'; wake() }
        else if (s.ready) { page = 'present'; wake() }
        else browse('open')
    }
    function browse(kind) {
        pausePresentation()
        if (boardActive) { board = ''; stage.ink = photoInk; chooseTool('pan') }
        slideshow = false
        gallery = false
        wake()
        studio.browse(kind)
    }
    function addPage() {
        if (!boardActive || gallery) return
        if (pages >= 64) { hint('已达 64 页，请先导出并清空旧页后复用'); return }
        if (board === 'white') { whiteCount++; whitePage = whiteCount }
        else { blackCount++; blackPage = blackCount }
        wake()
    }
    function exportBoard() {
        if (!boardActive || gallery || s.exporting) return
        wake()
        studio.exportBoard(board, boardPage, JSON.stringify(stage.strokes), stage.width, stage.height)
    }
    function exportNotes() {
        if (boardActive || page === 'workbench') return
        pausePresentation()
        wake()
        if (!stage.pageKey || stage.photoWidth <= 0) { hint('请先打开图片并暂停'); return }
        studio.exportNotes(JSON.stringify(stage.strokes), stage.photoWidth)
    }
    function transferNotes(save) {
        if (boardActive || page === 'workbench') return
        pausePresentation()
        const key = stage.pageKey
        if (!key) { hint('请暂停后再操作当前帧'); return }
        if (save) studio.saveNotes(JSON.stringify(stage.strokes))
        else {
            const text = studio.loadNotes()
            if (text && key !== stage.pageKey) hint('当前帧已切换，未载入标注')
            else if (text && !stage.restoreNotes(text)) hint('标注格式无效或超出上限，原标注已保留')
            else if (text) hint('已载入当前帧标注 · 可撤销')
        }
        wake()
    }
    function step(delta) {
        if (boardActive) {
            if (gallery || boardPage + delta < 1 || boardPage + delta > pages) return
            if (board === 'white') whitePage += delta
            else blackPage += delta
            wake()
            return
        }
        if (page === 'workbench' || !album.length) return
        if (slideshow) slides.restart()
        studio.go(s.index + delta)
        wake()
    }
    function toggleShow() {
        if (boardActive) return
        if (album.length < 2) { hint('请先打开包含多张图片的文件夹'); return }
        if (page === 'workbench') page = 'present'
        gallery = false
        tool = 'pan'
        slideshow = !slideshow
        if (slideshow) { controls = false; idleTimer.restart() }
        else wake()
    }
    function seek(frame) {
        if (page === 'workbench') return
        slideshow = false
        studio.seek(frame)
        wake()
    }
    function play() {
        if (page === 'workbench') return
        slideshow = false
        tool = 'pan'
        studio.play()
        wake()
    }
    function toggleFull() {
        if (full) visibility = previousVisibility
        else { previousVisibility = visibility === Window.Maximized ? Window.Maximized : Window.Windowed; showFullScreen() }
        wake()
    }
    function chooseTool(mode) {
        tool = mode
        if (mode !== 'pan' && mode !== 'laser') pausePresentation()
        wake()
    }
    function toggleGallery() {
        if (page !== 'present' || !album.length) return
        gallery = !gallery
        wake()
    }
    function openFromGallery(index) {
        gallery = false
        if (boardActive) switchBoard('')
        page = 'present'
        studio.go(index)
        wake()
    }

    onReadyChanged: {
        if (!ready) { stage.fit(); tool = 'pan' }
        else {
            if (slideshow) { slides.restart(); if (s.motion) fade.restart() }
            if (controls && !slideshow) wake()
        }
    }
    onGalleryChanged: {
        wake()
        if (gallery) {
            slideshow = false
            Qt.callLater(() => grid.positionViewAtIndex(s.index, GridView.Center))
        }
    }
    onSChanged: syncLanding()
    Component.onCompleted: { seenAsset = s.asset || ''; seenReady = !!s.ready; wake() }
    Connections { target: studio; function onNotice(text) { win.hint(text) } }
    Timer { id: dismiss; interval: 3200; onTriggered: win.message = '' }
    Timer {
        id: idleTimer; interval: 3600
        onTriggered: {
            if (exportPanel.opened || stage.interacting || scrub.pressed || win.s.busy && !win.ready ||
                (win.controls && (panelHover.hovered || topHover.hovered || toolsHover.hovered))) restart()
            else if (win.ready && !win.gallery && win.page !== 'workbench') win.controls = false
        }
    }
    Timer {
        id: slides; interval: win.seconds * 1000; repeat: true; running: win.slideshow
        onTriggered: {
            if (win.album.length < 2) win.slideshow = false
            else if (!stage.interacting && (win.ready || !win.s.busy)) studio.go(win.s.index + 1)
        }
    }
    Shortcut { sequence: 'Ctrl+O'; enabled: !exportPanel.opened; onActivated: win.browse('open') }
    Shortcut { sequence: 'Ctrl+Shift+O'; enabled: !exportPanel.opened; onActivated: win.browse('folder') }
    Shortcut { sequence: 'Left'; enabled: !exportPanel.opened; onActivated: win.step(-1) }
    Shortcut { sequence: 'Right'; enabled: !exportPanel.opened; onActivated: win.step(1) }
    Shortcut { sequence: 'Space'; enabled: !exportPanel.opened; onActivated: win.slideshow || !win.animated ? win.toggleShow() : win.play() }
    Shortcut { sequence: 'P'; enabled: !exportPanel.opened && win.animated; onActivated: win.play() }
    Shortcut { sequence: ','; enabled: !exportPanel.opened && win.animated; onActivated: win.seek(win.s.frame - 1) }
    Shortcut { sequence: '.'; enabled: !exportPanel.opened && win.animated; onActivated: win.seek(win.s.frame + 1) }
    Shortcut { sequence: 'Ctrl+Z'; enabled: !exportPanel.opened; onActivated: { stage.undo(); win.wake() } }
    Shortcut { sequence: 'Ctrl+N'; enabled: !exportPanel.opened && win.boardActive; onActivated: win.addPage() }
    Shortcut { sequence: 'Ctrl+S'; enabled: !exportPanel.opened && win.boardActive; onActivated: win.exportBoard() }
    Shortcut { sequence: 'F'; enabled: !exportPanel.opened; onActivated: { stage.fit(); win.wake() } }
    Shortcut { sequence: 'G'; enabled: !exportPanel.opened && win.page === 'present' && win.album.length > 0; onActivated: win.toggleGallery() }
    Shortcut { sequence: 'F11'; enabled: !exportPanel.opened; onActivated: win.toggleFull() }
    Shortcut { sequence: 'Tab'; enabled: !exportPanel.opened && win.page !== 'workbench' && win.ready && !win.gallery; onActivated: win.controls ? win.controls = false : win.wake() }
    Shortcut {
        sequence: 'Escape'
        onActivated: {
            if (exportPanel.opened) exportPanel.close()
            else if (win.gallery) win.gallery = false
            else if (win.boardActive) win.switchBoard('')
            else if (win.full) win.toggleFull()
            else if (win.page === 'present' && (win.slideshow || win.tool !== 'pan')) {
                win.slideshow = false; win.chooseTool('pan')
            } else if (win.page === 'present') win.showPage('workbench')
        }
    }

    component Key: StageKey {
        height: win.keyHeight
        width: Math.max(58, implicitWidth)
    }

    // The canvas keeps its own touch handling; only the chrome around it is new.
    StageCanvas {
        id: stage; objectName: 'stage'
        anchors.fill: parent; snapshot: win.s; tool: win.tool
        visible: win.page !== 'workbench'; board: win.board; boardPage: win.boardPage
        NumberAnimation { id: fade; target: stage; property: 'opacity'; from: 0; to: 1; duration: 160; easing.type: Easing.OutCubic }
        // During a live slideshow only a real press/touch reveals the chrome;
        // hover under a hidden toolbar must not undo the hide immediately.
        onActivity: if (!win.slideshow || win.controls || stage.interacting) win.wake()
        onEngaged: win.slideshow = false
        onWarning: text => win.hint(text)
        onSwipe: direction => win.step(direction)
    }

    Item {
        id: presentEmpty
        anchors.fill: parent
        visible: win.page === 'present' && !win.boardActive && win.s.index < 0 && !win.s.busy
        Column {
            anchors.centerIn: parent
            spacing: 10
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: '还没有可展示的画面'; color: tone.ink
                font.family: tone.fontDisplay; font.pixelSize: tone.typeSize('title', win.width); font.weight: Font.DemiBold
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: '打开图片或文件夹，或在工作台继续'; color: tone.muted
                font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', win.width)
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 8
                UiButton { label: '打开图片'; icon: 'image'; primary: true; onClicked: win.browse('open') }
                UiButton { label: '打开文件夹'; icon: 'folder-open'; onClicked: win.browse('folder') }
                UiButton { label: '工作台'; icon: 'arrow-left'; onClicked: win.showPage('workbench') }
            }
        }
    }
    Text {
        anchors.centerIn: parent
        visible: win.page === 'present' && !win.ready && win.s.index >= 0
        text: win.s.busy ? '正在解码…' : '无法显示此文件，请切换图片或打开图库'
        font.family: tone.fontUi; font.pixelSize: 18; color: tone.muted
    }

    Workbench {
        id: workbench; objectName: 'workbench'
        anchors.top: topBar.bottom; anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        opacity: win.page === 'workbench' ? 1 : 0
        visible: opacity > .001
        Behavior on opacity { enabled: !!win.s.motion; NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        stage: true
        boardActive: win.boardActive
        boardName: win.boardName
        onOpenFile: win.browse('open')
        onOpenFolder: win.browse('folder')
        onContinueWork: win.resumeWork()
        onNewBoard: win.switchBoard('white')
    }

    // Unified, solid main bar: Prism / 工作台 / 展示 / 画板 / title / global actions.
    Rectangle {
        id: topBar
        objectName: 'topBar'
        anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
        height: win.topHeight
        color: tone.surfaceChrome
        z: 10
        visible: win.controls
        enabled: win.controls
        Behavior on color { enabled: !!win.s.motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
        HoverHandler { id: topHover }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tone.hairline }
        Row {
            id: brand
            anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Rectangle { width: 4; height: 16; radius: 1; color: tone.accentCopper; anchors.verticalCenter: parent.verticalCenter }
            Text {
                text: 'Prism'; color: tone.ink; anchors.verticalCenter: parent.verticalCenter
                font.family: tone.fontDisplay; font.pixelSize: 17; font.weight: Font.DemiBold
            }
        }
        Row {
            id: nav
            anchors.left: brand.right; anchors.leftMargin: 18; anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            UiButton { objectName: 'navWorkbench'; label: '工作台'; ghost: true; compact: true; active: win.page === 'workbench'; onClicked: win.showPage('workbench') }
            UiButton { objectName: 'navPresent'; label: '展示'; ghost: true; compact: true; active: win.page === 'present'; onClicked: win.showPage('present') }
            UiButton { objectName: 'navBoard'; label: '画板'; ghost: true; compact: true; active: win.page === 'board'; onClicked: win.showPage('board') }
            StageKey { objectName: 'workspaces'; label: '工具'; icon: 'grid'; onClicked: hub.toggle() }
        }
        Column {
            id: heading
            visible: win.page !== 'workbench'
            anchors.left: nav.right; anchors.leftMargin: 16; anchors.right: actions.left; anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1
            Text {
                width: parent.width; textFormat: Text.PlainText; elide: Text.ElideMiddle
                text: win.page === 'board' ? win.boardName : (win.s.name || '展示')
                color: tone.ink; font.family: tone.fontDisplay
                font.pixelSize: tone.typeSize('ui', win.width) + 2; font.weight: Font.DemiBold
            }
            Text {
                visible: win.page === 'board' || win.ready
                width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight
                text: win.page === 'board' ? '独立笔迹 · 仅本次演示保留'
                    : (win.s.index + 1) + '  /  ' + win.album.length + '    ' + win.s.info
                color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', win.width)
            }
        }
        Row {
            id: actions
            anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            StageKey {
                objectName: 'openImageKey'
                label: win.width >= 1120 ? '打开图片' : ''; icon: 'image'
                Accessible.name: '打开图片'
                onClicked: win.browse('open')
            }
            StageKey {
                objectName: 'openFolderKey'
                label: win.width >= 1120 ? '打开文件夹' : ''; icon: 'folder'
                Accessible.name: '打开文件夹'
                onClicked: win.browse('folder')
            }
            StageKey {
                id: exportKey; objectName: 'exportKey'
                label: win.width >= 1120 ? '导出' : ''; icon: 'export'
                Accessible.name: '导出设置'
                onClicked: win.openExport()
            }
            StageKey {
                id: settingsKey; objectName: 'settingsKey'
                label: '设置'; icon: 'settings'
                onClicked: win.openSettings()
            }
            Rectangle { width: 1; height: 20; color: tone.hairline; anchors.verticalCenter: parent.verticalCenter }
            StageKey {
                objectName: 'themeKey'
                label: win.width >= 1360 ? (win.silver ? '石墨' : '钛银') : ''; icon: 'theme'
                Accessible.name: '切换主题'
                onClicked: { studio.action('theme'); win.wake() }
            }
            StageKey {
                objectName: 'fullKey'
                label: win.width >= 1360 ? (win.full ? '退出全屏' : '全屏') : ''; icon: 'full'
                Accessible.name: win.full ? '退出全屏' : '全屏'
                onClicked: win.toggleFull()
            }
            StageKey {
                objectName: 'exitKey'
                label: win.width >= 1360 ? '退出' : ''; icon: 'exit'
                Accessible.name: '退出'
                onClicked: win.close()
            }
        }
    }

    // Annotation tools live in a docked right-hand panel, not a second toolbar.
    Rectangle {
        id: toolsPanel
        objectName: 'toolsPanel'
        anchors.right: parent.right; anchors.top: topBar.bottom; anchors.bottom: bottomBar.top
        width: 208
        color: tone.surfacePanel
        z: 10
        visible: win.controls && win.page !== 'workbench' && !win.gallery && (win.boardActive || win.s.ready)
        enabled: visible
        HoverHandler { id: toolsHover }
        Rectangle { anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom; width: 1; color: tone.hairline }
        Flickable {
            anchors.fill: parent; anchors.margins: 12
            contentWidth: width; contentHeight: toolsColumn.implicitHeight
            clip: true; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: toolsColumn
                width: parent.width; spacing: 6
                Text { text: '标注'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', win.width) }
                Grid {
                    columns: 2; spacing: 4; width: parent.width
                    Repeater {
                        model: [['pan','平移'], ['laser','激光笔'], ['pen','画笔'], ['highlighter','荧光笔'],
                                ['line','直线'], ['arrow','箭头'], ['rect','矩形'], ['ellipse','椭圆'], ['eraser','整笔擦']]
                        Key {
                            required property var modelData
                            width: (toolsColumn.width - 4) / 2
                            icon: modelData[0]; label: modelData[1]; active: win.tool === modelData[0]
                            onClicked: win.chooseTool(modelData[0])
                        }
                    }
                }
                Rectangle { width: parent.width; height: 1; color: tone.hairline }
                Text { text: '笔色 / 粗细'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', win.width) }
                Row {
                    spacing: 4
                    Repeater {
                        model: win.board === 'white' ? ['#21458d', '#136750', '#ba2446'] : ['#80ffcc', '#ffd070', '#ff7089']
                        Key {
                            required property string modelData
                            width: 52; swatch: modelData; label: '笔色 ' + modelData
                            active: stage.ink.toString() === modelData
                            onClicked: { stage.ink = modelData; win.chooseTool(stage.drawable ? win.tool : 'pen') }
                        }
                    }
                }
                Row {
                    spacing: 4
                    Key {
                        width: (toolsColumn.width - 4) / 2
                        label: '粗细 · ' + (stage.penWidth * (win.tool === 'highlighter' ? 5 : 1))
                        onClicked: {
                            stage.penWidth = stage.penWidth === 2 ? 4 : stage.penWidth === 4 ? 8 : 2
                            win.chooseTool(stage.drawable ? win.tool : 'pen')
                        }
                    }
                    Key { width: (toolsColumn.width - 4) / 2; label: '撤销'; enabled: stage.canUndo; onClicked: { stage.undo(); win.wake() } }
                }
                Row {
                    spacing: 4
                    Key { width: (toolsColumn.width - 4) / 2; label: '清空'; enabled: stage.strokeCount > 0; onClicked: { stage.clearInk(); win.wake() } }
                    Key { visible: !win.boardActive; width: (toolsColumn.width - 4) / 2; label: '保存标注'; onClicked: win.transferNotes(true) }
                }
                Row {
                    visible: !win.boardActive; spacing: 4
                    Key { width: toolsColumn.width; label: '载入标注'; onClicked: win.transferNotes(false) }
                }
                Text {
                    visible: win.boardActive; width: parent.width
                    text: '笔迹仅本次会话保留，退出前请导出本页。'
                    color: tone.muted; wrapMode: Text.WordWrap
                    font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', win.width)
                }
            }
        }
    }

    // Bottom bar only carries context for the current page.
    Rectangle {
        id: bottomBar
        objectName: 'bottomBar'
        anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
        height: bottomColumn.implicitHeight + 14
        color: tone.surfaceChrome
        z: 10
        visible: win.controls && win.page !== 'workbench' && !win.gallery && (win.boardActive || win.s.index >= 0)
        enabled: visible
        HoverHandler { id: panelHover }
        Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: tone.hairline }
        Column {
            id: bottomColumn
            anchors.horizontalCenter: parent.horizontalCenter; anchors.verticalCenter: parent.verticalCenter
            spacing: 5
            Row {
                id: framesRow
                visible: win.animated && win.page === 'present'
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
                Key { label: '上一帧'; onClicked: win.seek(win.s.frame - 1) }
                Key { label: win.s.playing ? '暂停' : '播放'; active: true; onClicked: win.play() }
                Key { label: '下一帧'; onClicked: win.seek(win.s.frame + 1) }
                Rail {
                    id: scrub; width: 238; height: win.keyHeight; high: Math.max(1, win.s.count - 1); value: win.s.frame
                    property bool pressed: touch.active
                    PointHandler { id: touch; onActiveChanged: if (active) { win.slideshow = false; win.wake() } }
                    onCommit: amount => win.seek(Math.round(amount))
                }
                Text {
                    width: 105; height: win.keyHeight; verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter
                    text: (Math.round(scrub.current) + 1) + ' / ' + win.s.count
                    color: tone.ink; font.family: tone.fontData; font.pixelSize: tone.typeSize('data', win.width)
                }
                Key { label: win.s.speed + '×'; onClicked: { studio.action('speed'); win.wake() } }
            }
            Row {
                id: presentRow
                visible: win.page === 'present'
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
                Key { label: '‹ 上一张'; width: 84; onClicked: win.step(-1) }
                Key { label: win.slideshow ? '停止轮播' : '开始轮播'; primary: true; onClicked: win.toggleShow() }
                Key { label: win.seconds + ' 秒'; active: win.slideshow; onClicked: { win.seconds = ({3:5, 5:10, 10:15, 15:30, 30:3})[win.seconds] || 5; win.wake() } }
                Key { label: '下一张 ›'; width: 84; onClicked: win.step(1) }
                Rectangle { width: 1; height: 22; color: tone.hairline; anchors.verticalCenter: parent.verticalCenter }
                Key { objectName: 'galleryKey'; icon: 'grid'; label: '图库'; enabled: win.album.length > 0; onClicked: win.toggleGallery() }
                Rectangle { width: 1; height: 22; color: tone.hairline; anchors.verticalCenter: parent.verticalCenter }
                Key { objectName: 'exportNotes'; icon: 'export'; label: '导出标注'; enabled: win.ready && !win.boardActive; onClicked: win.exportNotes() }
                Rectangle { width: 1; height: 22; color: tone.hairline; anchors.verticalCenter: parent.verticalCenter }
                Key { label: '−'; enabled: win.ready && stage.zoom > 1; onClicked: { stage.magnify(0.8, stage.width / 2, stage.height / 2); win.wake() } }
                Key { label: stage.zoom === 1 ? '适应' : Math.round(stage.zoom * 100) + '%'; width: 78; onClicked: { stage.fit(); win.wake() } }
                Key { label: '＋'; enabled: win.ready && stage.zoom < 16; onClicked: { stage.magnify(1.25, stage.width / 2, stage.height / 2); win.wake() } }
            }
            Row {
                id: boardRow
                visible: win.page === 'board'
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
                Key { objectName: 'boardWhite'; label: '白板'; active: win.board === 'white'; onClicked: win.switchBoard('white') }
                Key { objectName: 'boardBlack'; label: '黑板'; active: win.board === 'black'; onClicked: win.switchBoard('black') }
                Rectangle { width: 1; height: 22; color: tone.hairline; anchors.verticalCenter: parent.verticalCenter }
                Key { label: '‹ 上一页'; width: 84; enabled: win.boardPage > 1; onClicked: win.step(-1) }
                Text {
                    text: win.boardPage + ' / ' + win.pages
                    color: tone.ink; font.family: tone.fontData; font.pixelSize: tone.typeSize('data', win.width)
                    width: 70; height: win.keyHeight; verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter
                }
                Key { label: '下一页 ›'; width: 84; enabled: win.boardPage < win.pages; onClicked: win.step(1) }
                Key { objectName: 'addPage'; label: '＋ 新页'; primary: true; onClicked: win.addPage() }
                Key { objectName: 'exportBoard'; icon: 'export'; label: win.s.exporting ? '导出中' : '导出本页'; enabled: !win.s.exporting; onClicked: win.exportBoard() }
                Key { label: stage.zoom === 1 ? '适应' : Math.round(stage.zoom * 100) + '%'; width: 80; onClicked: { stage.fit(); win.wake() } }
            }
        }
    }

    Rectangle {
        id: galleryPanel
        anchors.top: topBar.bottom; anchors.topMargin: 10
        anchors.left: parent.left; anchors.leftMargin: 12
        anchors.right: parent.right; anchors.rightMargin: 12
        anchors.bottom: parent.bottom; anchors.bottomMargin: 12
        color: tone.surfacePanel; border.width: 1; border.color: tone.hairline
        radius: tone.radiusPanel
        z: 20
        visible: win.gallery
        Rectangle {
            id: galleryHead
            anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
            height: 44
            color: 'transparent'
            Text {
                id: galleryTitle; x: 16; anchors.verticalCenter: parent.verticalCenter
                text: '图库'; color: tone.ink; font.family: tone.fontDisplay; font.pixelSize: tone.typeSize('ui', win.width) + 2; font.weight: Font.DemiBold
            }
            Text {
                anchors.left: galleryTitle.right; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
                text: win.album.length + ' 张'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', win.width)
            }
            UiButton {
                anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                label: '关闭图库'; icon: 'x'; ghost: true; compact: true
                onClicked: win.gallery = false
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: tone.hairline }
        }
        GridView {
            id: grid
            anchors.top: galleryHead.bottom; anchors.topMargin: 8
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 14
            clip: true
            cellWidth: width / Math.max(1, Math.floor(width / 178)); cellHeight: 164
            model: win.gallery ? win.album : null; currentIndex: win.s.index
            boundsBehavior: Flickable.StopAtBounds
            delegate: Rectangle {
                required property int index
                required property string modelData
                width: grid.cellWidth - 8; height: grid.cellHeight - 8; radius: tone.radius
                color: tone.surfaceField; border.width: 1; border.color: index === win.s.index ? tone.accentCopper : tone.hairline
                Image {
                    x: 10; y: 10; width: parent.width - 20; height: 108
                    source: parent.modelData; asynchronous: true; autoTransform: true
                    sourceSize: Qt.size(352, 216); fillMode: Image.PreserveAspectFit
                }
                Text {
                    x: 12; y: 127; width: parent.width - 24; elide: Text.ElideMiddle; textFormat: Text.PlainText
                    text: (parent.index + 1) + '   ' + decodeURIComponent(parent.modelData.split('/').pop())
                    color: tone.ink; font.family: tone.fontUi; font.pixelSize: 13
                }
                MouseArea {
                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                    onClicked: win.openFromGallery(parent.index)
                }
            }
        }
    }

    Rectangle {
        visible: win.message.length > 0; y: win.topHeight + 12; anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(win.width - 56, note.implicitWidth + 44); height: 44
        radius: tone.radius; color: tone.surfacePanel; border.width: 1; border.color: tone.controlBorder
        z: 30
        Text {
            id: note; anchors.centerIn: parent; width: parent.width - 40; elide: Text.ElideRight
            text: win.message; textFormat: Text.PlainText; color: tone.ink
            font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', win.width)
        }
    }
    DropArea {
        anchors.fill: parent
        onDropped: event => {
            if (!event.hasUrls) return
            win.switchBoard('')
            win.slideshow = win.gallery = false
            win.wake()
            studio.drop(event.urls[0])
        }
    }
    Workspaces { id: hub; anchors.fill: parent; stage: true; enabled: !exportPanel.opened; onPrepare: { win.pausePresentation(); win.wake(); } }
    ExportDrawer { id: exportPanel; objectName: 'exportPanel'; anchors.fill: parent; z: 1000 }
    Shortcut { sequence: 'Ctrl+,'; enabled: !exportPanel.opened; onActivated: win.openSettings() }
}
