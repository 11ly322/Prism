import QtQuick
import QtQuick.Window

Window {
    id: win
    objectName: 'bigScreen'
    visible: true
    width: 1280; height: 800
    minimumWidth: 800; minimumHeight: 540
    color: silver ? '#cacac7' : '#161616'
    title: (boardActive ? boardName + '  —  ' : s.ready ? s.name + '  —  ' : '') + 'Prism 10 BigScreen 10.0.0'
    readonly property var s: studio.state
    readonly property var album: studio.album
    property string board: ''
    readonly property bool boardActive: board !== ''
    property int whitePage: 1
    property int blackPage: 1
    property int whiteCount: 1
    property int blackCount: 1
    readonly property int page: board === 'white' ? whitePage : blackPage
    readonly property int pages: board === 'white' ? whiteCount : blackCount
    readonly property string boardName: (board === 'white' ? '白板' : '黑板') + '  ·  ' + page + ' / ' + pages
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
        studio.exportBoard(board, page, JSON.stringify(stage.strokes), stage.width, stage.height)
    }
    readonly property bool ready: boardActive || s.ready
    readonly property bool full: visibility === Window.FullScreen
    readonly property bool animated: !boardActive && s.count > 1
    property bool gallery: false
    property bool controls: true
    property bool slideshow: false
    property int seconds: 5
    property string tool: 'pan'
    property string message: ''
    property int previousVisibility: Window.Windowed
    readonly property bool silver: !!s.silver
    readonly property color face: silver ? '#212120' : '#ededeb'
    readonly property color muted: silver ? '#60605e' : '#aaa9a6'
    readonly property color seam: silver ? '#b7b7b4' : '#444443'
    readonly property color surface: silver ? '#ededeb' : '#232323'
    readonly property color accent: silver ? '#ae3527' : '#f26854'
    readonly property int keyHeight: width >= 1400 && height >= 820 ? 62 : 56

    function openSettings() {
        pausePresentation(); wake(); exportPanel.openFrom(settingsKey)
    }
    function wake() { controls = true; idleTimer.restart() }
    function hint(text) { message = text; dismiss.restart() }
    function pausePresentation() {
        slideshow = false
        if (s.playing) studio.play()
    }
    property color photoInk: '#80ffcc'
    function switchBoard(next) {
        if (next === board) return
        pausePresentation()
        gallery = false
        if (!boardActive) photoInk = stage.ink
        board = next
        stage.ink = !next ? photoInk : next === 'white' ? '#21458d' : '#80ffcc'
        chooseTool(next ? 'pen' : 'pan')
    }
    function exportNotes() {
        pausePresentation()
        wake()
        if (boardActive || !stage.pageKey || stage.photoWidth <= 0) { hint('请先打开图片并暂停'); return }
        studio.exportNotes(JSON.stringify(stage.strokes), stage.photoWidth)
    }
    function browse(kind) { switchBoard(''); slideshow = gallery = false; wake(); studio.browse(kind) }
    function step(delta) {
        if (boardActive) {
            if (gallery || page + delta < 1 || page + delta > pages) return
            if (board === 'white') whitePage += delta
            else blackPage += delta
            wake()
            return
        }
        if (!album.length) return
        if (slideshow) slides.restart()
        studio.go(s.index + delta)
    }
    function toggleShow() {
        if (boardActive) return
        if (album.length < 2) { hint('请先打开包含多张图片的文件夹'); return }
        gallery = false
        tool = 'pan'
        slideshow = !slideshow
        wake()
    }
    function seek(frame) { slideshow = false; studio.seek(frame); wake() }
    function play() { slideshow = false; tool = 'pan'; studio.play(); wake() }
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
    function transferNotes(save) {
        if (boardActive) return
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
    Component.onCompleted: wake()
    Connections { target: studio; function onNotice(text) { win.hint(text) } }
    Timer { id: dismiss; interval: 3200; onTriggered: win.message = '' }
    Timer {
        id: idleTimer; interval: 3600
        onTriggered: {
            if (exportPanel.opened || stage.interacting || scrub.pressed || win.s.busy && !win.ready ||
                (!win.slideshow && (panelHover.hovered || topHover.hovered))) restart()
            else if (win.ready && !win.gallery) win.controls = false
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
    Shortcut { sequence: 'Ctrl+Z'; enabled: !exportPanel.opened; onActivated: stage.undo() }
    Shortcut { sequence: 'Ctrl+N'; enabled: !exportPanel.opened && win.boardActive; onActivated: win.addPage() }
    Shortcut { sequence: 'Ctrl+S'; enabled: !exportPanel.opened && win.boardActive; onActivated: win.exportBoard() }
    Shortcut { sequence: 'F'; enabled: !exportPanel.opened; onActivated: stage.fit() }
    Shortcut { sequence: 'G'; enabled: !exportPanel.opened && win.album.length > 0; onActivated: win.gallery = !win.gallery }
    Shortcut { sequence: 'F11'; enabled: !exportPanel.opened; onActivated: win.toggleFull() }
    Shortcut { sequence: 'Tab'; enabled: !exportPanel.opened && win.ready && !win.gallery; onActivated: win.controls ? win.controls = false : win.wake() }
    Shortcut {
        sequence: 'Escape'
        onActivated: {
            if (exportPanel.opened) exportPanel.close()
            else if (win.gallery) win.gallery = false
            else if (win.boardActive) win.switchBoard('')
            else if (win.full) win.toggleFull()
            else { win.slideshow = false; win.chooseTool('pan') }
        }
    }

    component Key: StageKey {
        height: win.keyHeight
        width: Math.max(58, implicitWidth)
        onClicked: win.wake()
    }
    component Glass: Rectangle {
        color: win.surface; radius: 6; border.color: win.seam
        MouseArea { anchors.fill: parent; onPressed: win.wake() }
    }
    StageCanvas {
        id: stage; objectName: 'stage'
        anchors.fill: parent; snapshot: win.s; tool: win.tool
        visible: win.ready; board: win.board; boardPage: win.page
        NumberAnimation { id: fade; target: stage; property: 'opacity'; from: 0; to: 1; duration: 340; easing.type: Easing.OutCubic }
        onActivity: win.wake()
        onEngaged: win.slideshow = false
        onWarning: text => win.hint(text)
        onSwipe: direction => win.step(direction)
    }
    Item {
        anchors.fill: parent; visible: !win.boardActive && win.s.index < 0
        Rectangle {
            anchors.centerIn: parent; anchors.verticalCenterOffset: 28
            width: Math.min(parent.width - 120, 1000); height: Math.min(parent.height - 176, 560)
            color: 'transparent'; border.color: win.seam
            Repeater {
                model: 4
                Item {
                    required property int index
                    x: index % 2 ? parent.width - 1 : 0
                    y: index > 1 ? parent.height - 1 : 0
                    Rectangle { x: -7; width: 15; height: 1; color: win.muted }
                    Rectangle { y: -7; height: 15; width: 1; color: win.muted }
                }
            }
            Row {
                x: 18; y: 16; spacing: 4
                Repeater {
                    model: 11
                    Rectangle {
                        required property int index
                        width: 12; height: 6
                        color: Qt.hsla(0,0,.08 + index*.085,1)
                    }
                }
            }
            Text { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 16; text: '10   /   ALPHA 06'; color: win.muted; font.pixelSize: 11; font.letterSpacing: 2 }
            Column {
                anchors.centerIn: parent; spacing: 14
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter; spacing: 5
                    Repeater {
                        model: 3
                        Rectangle {
                            required property int index
                            width: 9; height: 34; rotation: 24
                            color: index === 2 ? win.accent : index ? win.face : win.muted
                        }
                    }
                }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: 'Prism BigScreen'; color: win.face; font.pixelSize: 38; font.weight: Font.DemiBold }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: '拖入照片或文件夹，开始大屏演示'; font.pixelSize: 14; color: win.muted }
                Row {
                    spacing: 8
                    Key { width: 146; primary: true; icon: 'image'; label: '打开图片'; onClicked: win.browse('open') }
                    Key { width: 146; icon: 'folder'; label: '打开文件夹'; onClicked: win.browse('folder') }
                }
            }
        }
    }
    Text {
        anchors.centerIn: parent; visible: !win.ready && win.s.index >= 0
        text: win.s.busy ? '正在解码…' : '无法显示此文件，请切换图片或打开图库'
        font.pixelSize: 18; color: win.muted
    }
    Item {
        id: hud
        anchors.fill: parent
        opacity: win.controls || (!win.ready && !win.s.busy) || win.gallery ? 1 : 0
        enabled: opacity > 0.95
        visible: opacity > 0
        Behavior on opacity { enabled: win.s.motion; NumberAnimation { duration: 160 } }
        Glass {
            id: top
            anchors.horizontalCenter: parent.horizontalCenter; y: 12
            width: Math.min(parent.width - 24, 1440); height: win.keyHeight + 8
            HoverHandler { id: topHover }
            Row {
                id: brand; visible: win.width > 980; width: visible ? implicitWidth : 0; x: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 10
                Rectangle { width: 4; height: 16; rotation: 20; color: win.accent; anchors.verticalCenter: parent.verticalCenter }
                Text { text: 'PRISM  /  10'; color: win.face; font.pixelSize: 14; font.bold: true; font.letterSpacing: 1.5 }
            }
            Column {
                anchors.left: brand.right; anchors.leftMargin: 24; anchors.right: actions.left; anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter; spacing: 3
                Text {
                    width: parent.width; text: win.boardActive ? win.boardName : win.s.name || 'BIGSCREEN'; textFormat: Text.PlainText
                    color: win.face; elide: Text.ElideMiddle; font.pixelSize: 16; font.weight: Font.DemiBold
                }
                Text {
                    visible: win.ready; width: parent.width; elide: Text.ElideRight; font.pixelSize: 12; color: win.muted
                    text: win.boardActive ? '独立笔迹 · 仅本次演示保留' : (win.s.index + 1) + '  /  ' + win.album.length + '      ' + win.s.info
                }
            }
            Row {
                id: actions; anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                Key { icon: 'image'; label: '打开图片'; onClicked: win.browse('open') }
                Key { icon: 'folder'; label: '文件夹'; onClicked: win.browse('folder') }
                Key { icon: 'board'; label: win.board === 'black' ? '返回图片' : '黑板'; active: win.board === 'black'; onClicked: win.switchBoard(active ? '' : 'black') }
                Key { icon: 'board'; label: win.board === 'white' ? '返回图片' : '白板'; active: win.board === 'white'; onClicked: win.switchBoard(active ? '' : 'white') }
                Key { icon: 'grid'; label: win.gallery ? '收起图库' : '图库'; enabled: win.album.length > 0; active: win.gallery; onClicked: win.gallery = !win.gallery }
                Key { id: settingsKey; objectName: 'settingsKey'; label: '设置'; onClicked: win.openSettings() }
                Key { icon: 'theme'; label: win.silver ? '石墨灰' : '钛银'; onClicked: studio.action('theme') }
                Key { icon: 'full'; label: win.full ? '退出全屏' : '全屏'; active: win.full; onClicked: win.toggleFull() }
                Key { icon: 'exit'; label: '退出'; onClicked: win.close() }
            }
        }
        Glass {
            id: dock
            visible: (win.boardActive || win.s.index >= 0) && !win.gallery
            anchors.bottom: parent.bottom; anchors.bottomMargin: 18; anchors.horizontalCenter: parent.horizontalCenter
            width: Math.max(tools.width, win.boardActive ? boardNav.width : nav.width, win.animated ? frames.width : 0) + 22; height: rows.height + 10
            transform: Translate { y: win.controls ? 0 : 18
                Behavior on y { enabled: win.s.motion; SpringAnimation { spring: 3; damping: .52 } }
            }
            HoverHandler { id: panelHover }
            Column {
                id: rows; anchors.centerIn: parent; spacing: 2
                Row {
                    id: frames; visible: win.animated; anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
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
                        text: (Math.round(scrub.current) + 1) + ' / ' + win.s.count; color: win.face; font.pixelSize: 14
                    }
                    Key { label: win.s.speed + '×'; onClicked: studio.action('speed') }
                }
                Row {
                    id: tools; visible: win.ready; anchors.horizontalCenter: parent.horizontalCenter; spacing: 6
                    readonly property bool compact: win.width < 1240
                    property bool more: false
                    Row {
                        visible: !tools.compact || !tools.more; spacing: 2
                        Repeater {
                            model: [['pan','平移'], ['laser','激光笔'], ['pen','画笔'], ['highlighter','荧光笔'],
                                    ['line','直线'], ['arrow','箭头'], ['rect','矩形'], ['ellipse','圆形'], ['eraser','整笔擦']]
                            Key {
                                required property var modelData
                                icon: modelData[0]; label: modelData[1]; active: win.tool === modelData[0]
                                onClicked: win.chooseTool(modelData[0])
                            }
                        }
                    }
                    Row {
                        visible: !tools.compact || tools.more; spacing: 6
                        Repeater {
                            model: win.board === 'white' ? ['#21458d', '#136750', '#ba2446'] : ['#80ffcc', '#ffd070', '#ff7089']
                            Key {
                                required property string modelData
                                width: 56; swatch: modelData; label: '笔色 ' + modelData
                                active: stage.ink.toString() === modelData
                                onClicked: { stage.ink = modelData; win.chooseTool(stage.drawable ? win.tool : 'pen') }
                            }
                        }
                        Key {
                            label: '粗细 · ' + (stage.penWidth * (win.tool === 'highlighter' ? 5 : 1))
                            onClicked: {
                                stage.penWidth = stage.penWidth === 2 ? 4 : stage.penWidth === 4 ? 8 : 2
                                win.chooseTool(stage.drawable ? win.tool : 'pen')
                            }
                        }
                        Key { label: '清空'; enabled: stage.strokeCount > 0; onClicked: stage.clearInk() }
                        Key { visible: !win.boardActive; label: '保存标注'; onClicked: win.transferNotes(true) }
                        Key { visible: !win.boardActive; label: '载入标注'; onClicked: win.transferNotes(false) }
                    }
                    Key { label: '撤销'; enabled: stage.canUndo; onClicked: stage.undo() }
                    Key {
                        visible: tools.compact; active: true
                        label: tools.more ? '‹ 工具' : win.boardActive ? '笔色 / 粗细 ›' : '笔色 / 存取 ›'
                        onClicked: tools.more = !tools.more
                    }
                }
                Row {
                    id: boardNav; visible: win.boardActive; anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
                    Key { label: '‹  上一页'; width: 94; enabled: win.page > 1; onClicked: win.step(-1) }
                    Text {
                        text: win.page + ' / ' + win.pages; color: win.face; font.pixelSize: 15
                        width: 76; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignHCenter
                    }
                    Key { label: '下一页  ›'; width: 94; enabled: win.page < win.pages; onClicked: win.step(1) }
                    Key { objectName: 'addPage'; label: '＋ 新页'; width: 94; primary: true; onClicked: win.addPage() }
                    Rectangle { width: 1; height: 24; anchors.verticalCenter: parent.verticalCenter; color: win.seam }
                    Key { objectName: 'exportBoard'; icon: 'export'; label: win.s.exporting ? '导出中' : '导出本页'; enabled: !win.s.exporting; onClicked: win.exportBoard() }
                    Key { label: stage.zoom === 1 ? '适应' : Math.round(stage.zoom * 100) + '%'; width: 78; onClicked: stage.fit() }
                }
                Row {
                    id: nav; visible: !win.boardActive; anchors.horizontalCenter: parent.horizontalCenter; spacing: 7
                    Key { label: '‹  上一张'; width: 94; onClicked: win.step(-1) }
                    Key { label: win.slideshow ? '停止轮播' : '开始轮播'; width: 106; primary: true; onClicked: win.toggleShow() }
                    Key { label: win.seconds + ' 秒'; active: win.slideshow; onClicked: win.seconds = ({3:5, 5:10, 10:15, 15:30, 30:3})[win.seconds] || 5 }
                    Key { label: '下一张  ›'; width: 94; onClicked: win.step(1) }
                    Rectangle { width: 1; height: 24; anchors.verticalCenter: parent.verticalCenter; color: win.seam }
                    Key { objectName: 'exportNotes'; icon: 'export'; label: '导出标注'; enabled: win.ready && !win.boardActive; onClicked: win.exportNotes() }
                    Rectangle { width: 1; height: 24; anchors.verticalCenter: parent.verticalCenter; color: win.seam }
                    Key { label: '−'; enabled: stage.zoom > 1; onClicked: stage.magnify(0.8, stage.width/2, stage.height/2) }
                    Key { label: stage.zoom === 1 ? '适应' : Math.round(stage.zoom * 100) + '%'; width: 78; onClicked: stage.fit() }
                    Key { label: '＋'; enabled: win.ready && stage.zoom < 16; onClicked: stage.magnify(1.25, stage.width/2, stage.height/2) }
                }
            }
        }
        Glass {
            visible: win.gallery
            anchors.top: top.bottom; anchors.topMargin: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 18
            width: top.width; anchors.horizontalCenter: parent.horizontalCenter; color: win.surface
            GridView {
                id: grid; anchors.fill: parent; anchors.margins: 14; clip: true
                cellWidth: width / Math.max(1, Math.floor(width / 178)); cellHeight: 164
                model: win.gallery ? win.album : null; currentIndex: win.s.index
                boundsBehavior: Flickable.StopAtBounds
                delegate: Rectangle {
                    required property int index
                    required property string modelData
                    width: grid.cellWidth - 8; height: grid.cellHeight - 8; radius: 4
                    color: win.silver ? '#dededb' : '#303030'
                    Rectangle { width: parent.width - 16; x: 8; height: 2; anchors.bottom: parent.bottom; color: win.accent; visible: parent.index === win.s.index }
                    Image {
                        x: 10; y: 10; width: parent.width - 20; height: 108
                        source: parent.modelData; asynchronous: true; autoTransform: true
                        sourceSize: Qt.size(352, 216); fillMode: Image.PreserveAspectFit
                    }
                    Text {
                        x: 12; y: 127; width: parent.width - 24; elide: Text.ElideMiddle; textFormat: Text.PlainText
                        text: (parent.index + 1) + '   ' + decodeURIComponent(parent.modelData.split('/').pop())
                        color: win.face; font.pixelSize: 13
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { win.gallery = false; win.switchBoard(''); studio.go(parent.index) } }
                }
            }
        }
    }
    Rectangle {
        visible: win.message.length > 0; y: 110; anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(win.width - 56, note.implicitWidth + 44); height: 52; radius: 5; color: win.surface; border.color: win.seam
        Text { id: note; anchors.centerIn: parent; width: parent.width - 44; elide: Text.ElideRight; color: win.face; text: win.message; textFormat: Text.PlainText }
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
    MotionExport { id: exportPanel; objectName: 'exportPanel'; anchors.fill: parent; z: 1000 }
    Shortcut { sequence: 'Ctrl+,'; enabled: !exportPanel.opened; onActivated: win.openSettings() }
}
