pragma ComponentBehavior: Bound
import QtQuick

Column {
    id: rack
    required property bool sheet
    required property var dataState
    required property bool motion
    signal switchMode(bool samples)
    readonly property var names: dataState.filmNames || []
    readonly property var samples: dataState.samples || []
    readonly property int stock: (dataState.film || [0])[0]
    property int hovering: 0
    property int category: 0
    readonly property var kinds: ['全部','负片','电影','反转','黑白']
    // Stock numbers are stable recipe IDs, not positions within a filtered list.
    readonly property var kindIds: [0, 1,1,1,1, 2,2,2, 3,3, 4,4,4, 1,1,1,1, 2,1, 3,3, 4,4,4,4]
    readonly property string query: search.text.trim().toLowerCase().replace(/\s+/g,'')
    function matches(n) {
        const kind = kindIds[n]
        if (category && kind !== category) return false
        const key = String(n).padStart(2,'0')+' '+names[n-1]+' '+kinds[kind]
        return !query || key.toLowerCase().replace(/\s+/g,'').includes(query)
    }
    readonly property int resultCount: names.filter((name,i) => matches(i+1)).length
    function rewind() {
        preview(0)
        scroller.contentY = 0
        Qt.callLater(reveal)
    }
    function reveal() {
        if (!visible || !motion) return
        grid.forceLayout()
        let rank=0
        for (let i=0;i<tiles.count;i++) {
            const tile = tiles.itemAt(i)
            if (tile && tile.visible && tile.inView) tile.play(rank++)
        }
    }
    onQueryChanged: rewind()
    onCategoryChanged: rewind()
    function inspect(n) {
        const card=tiles.itemAt(n-1)
        if (!card || !card.visible || viewer.visible) return
        preview(0)
        search.focus=false
        scroller.cancelFlick()
        card.settle()
        viewer.origin=card
        viewer.number=n
        viewer.forceActiveFocus()
        viewer.travel(1)
    }
    // A scene overlay escapes the clipped shelf, without a second window.
    // Its first image shares the shelf's decoded thumbnail. The full-resolution
    // replacement cross-fades above it only once it has finished decoding.
    FocusScope {
        id: viewer; objectName: 'filmBoxViewer'; parent: rack.Window.contentItem
        anchors.fill: parent; z: 9500; visible: number > 0
        property int number: 0
        property Item origin
        property real progress: 0
        property bool closing: false
        property bool spin: false
        readonly property real fullWidth: Math.min(430, Math.max(300, width - 24))
        readonly property string title: '胶片详情   /   ' + (rack.names[number-1] || '')
        NumberAnimation {
            id: revealAnim; target: viewer; property: 'progress'
            duration: p.motionDrawer; easing.type: Easing.OutCubic
            onFinished: if (viewer.closing) viewer.finish()
        }
        function finish() { spin=false; number=0; origin=null; progress=0; closing=false; focus=false }
        function travel(end) {
            closing = !end
            if (!rack.motion) { if (end) progress = 1; else finish(); return }
            revealAnim.stop()
            revealAnim.from = progress
            revealAnim.to = end ? 1 : 0
            revealAnim.restart()
        }
        function hide() { if (visible && !closing) travel(0) }
        Keys.onShortcutOverride: event => { event.accepted=true }
        Keys.onPressed: event => {
            if (event.key===Qt.Key_Escape || event.key===Qt.Key_Back) hide()
            event.accepted=true
        }
        Rectangle { anchors.fill: parent; color: '#99000000'; opacity: Math.min(1, viewer.progress * 1.25) }
        MouseArea {
            anchors.fill: parent; acceptedButtons: Qt.AllButtons
            onClicked: viewer.hide(); onWheel: wheel => wheel.accepted=true
        }
        Rectangle {
            id: detail; objectName: 'stockDetail'
            anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
            width: viewer.fullWidth
            radius: p.radiusPanel; color: p.surfacePanel; border.width: 1; border.color: p.hairline
            opacity: Math.min(1, viewer.progress * 1.35)
            transform: Translate { x: (1 - viewer.progress) * 24 }
            Behavior on color { enabled: rack.motion; ColorAnimation { duration: p.motionStandard; easing.type: Easing.OutCubic } }
            MouseArea { anchors.fill: parent }
            Column {
                anchors.fill: parent; anchors.margins: 22; spacing: 12
                Row {
                    width: parent.width
                    Text { id: heading; text: viewer.title; color: p.ink; font.family: p.fontUi; font.pixelSize: p.typeSize('ui', viewer.width)+1; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width - 52; height: 28 }
                    Chip { label: '关闭'; icon: 'x'; compact: true; onClicked: viewer.hide() }
                }
                Rectangle { width: parent.width; height: 1; color: p.hairline }
                Item {
                    width: parent.width; height: Math.max(180, parent.height - 190)
                    Image {
                        anchors.fill: parent; fillMode: Image.PreserveAspectFit; sourceSize.width: 320; visible: !viewer.spin
                        source: !viewer.visible ? '' : rack.sheet ? rack.samples[viewer.number-1] || '' : 'boxes/'+viewer.number+'.png'
                        mipmap: true; asynchronous: true
                    }
                    Image {
                        id: hires; objectName: 'stockHires'; visible: !viewer.spin; anchors.fill: parent; fillMode: Image.PreserveAspectFit
                        asynchronous: true; mipmap: true
                        source: viewer.visible ? 'boxes/'+viewer.number+'.png' : ''
                        opacity: status === Image.Ready ? 1 : 0
                    }
                    Loader {
                        anchors.fill: parent; active: viewer.spin && viewer.number > 0
                        sourceComponent: Component { LabCarton { stock: viewer.number } }
                    }
                }
                Text {
                    width: parent.width; color: p.ink; font.family: p.fontUi; font.pixelSize: p.typeSize('ui', viewer.width)+2; font.weight: Font.DemiBold
                    text: rack.names[viewer.number-1] || ''
                }
                Text {
                    width: parent.width; color: p.muted; font.family: p.fontData; font.pixelSize: p.typeSize('caption', viewer.width)
                    text: String(viewer.number).padStart(2, '0') + '   ·   ' + (rack.kinds[rack.kindIds[viewer.number]] || '')
                }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap; color: p.muted; font.family: p.fontUi; font.pixelSize: p.typeSize('ui', viewer.width)
                    text: viewer.spin ? '立体胶片盒预览；应用胶片后可继续编辑参数。' : '点击应用将这款胶片套用到当前照片。详情只展示胶片外观，不改变照片直到应用。'
                }
                Row {
                    spacing: 8
                    Chip { objectName:'stockRotate'; label: viewer.spin ? '平面' : '3D'; active: viewer.spin; onClicked: viewer.spin=!viewer.spin }
                    Chip { label: '应用'; primary: true; onClicked: { studio.filmSet(0, viewer.number); viewer.hide() } }
                    Chip { objectName: 'stockBack'; label: '返回'; onClicked: viewer.hide() }
                }
            }
        }
    }
    Timer {
        id: dwell; interval: 150
        property int stock: 0
        onTriggered: if (rack.visible && rack.enabled && !scroller.moving) rack.preview(stock)
    }
    function preview(n) {
        dwell.stop()
        dwell.stock = 0
        if (hovering === n) return
        hovering = n
        studio.filmHover(n)
    }
    onVisibleChanged: if (!visible) { preview(0); search.focus=false; viewer.finish() } else Qt.callLater(reveal)
    onEnabledChanged: if (!enabled) { preview(0); viewer.finish() }
    onMotionChanged: if (!motion && viewer.visible) viewer.travel(viewer.closing ? 0 : 1)
    onSheetChanged: { preview(0); Qt.callLater(reveal) }
    Component.onCompleted: Qt.callLater(reveal)
    LabPalette { id: p }
    spacing: 8
    component Caption: Text {
        font.family: p.fontUi; font.pixelSize: 11; color: p.ink
        elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText
    }
    Item {
        width: parent.width; height: 30
        Caption { height: parent.height; text: '胶片库'; font.pixelSize: 13; font.bold: true }
        Caption { anchors.right: parent.right; height: parent.height; text: rack.resultCount+' / '+rack.names.length; color: p.muted }
    }
    Row {
        width: parent.width; spacing: 4
        Chip { objectName: 'filmBoxes'; width: (parent.width-4)/2; label: '胶片盒'; active: !rack.sheet; onClicked: rack.switchMode(false) }
        Chip { objectName: 'filmSheet'; width: (parent.width-4)/2; label: '试片'; active: rack.sheet; onClicked: rack.switchMode(true) }
    }
    Rectangle {
        width: parent.width; height: 29; radius: p.radius; color: p.field
        border.color: search.activeFocus ? p.accent : p.rule
        Behavior on border.color { enabled: rack.motion; ColorAnimation { duration: p.motionQuick; easing.type: Easing.OutCubic } }
        Caption { x: 8; height: parent.height; visible: !search.text && !search.preeditText; text: '搜索片名、编号或感光度'; color: p.muted }
        TextInput {
            id: search; objectName: 'filmSearch'; x: 8; width: parent.width-38; height: parent.height
            clip: true; color: p.ink; font.pixelSize: 12; verticalAlignment: TextInput.AlignVCenter
            selectByMouse: true; selectionColor: p.accent; maximumLength: 60
            Keys.onShortcutOverride: event => { event.accepted = true }
            Keys.onEscapePressed: { clear(); focus = false }
            onAccepted: focus = false
        }
        Chip { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; visible: !!search.text; label: '×'; onClicked: { search.clear(); search.focus = false } }
    }
    Row {
        width: parent.width; spacing: 2
        Repeater {
            model: rack.kinds
            delegate: Chip {
                required property int index
                required property string modelData
                objectName: 'filmFilter'+index; label: modelData; width: (parent.width-8)/5
                active: rack.category === index
                onClicked: { search.focus = false; rack.category = index }
            }
        }
    }
    Caption {
        visible: opacity > .001
        opacity: rack.resultCount ? 0 : 1
        Behavior on opacity { enabled: rack.motion; NumberAnimation { duration: p.motionQuick; easing.type: Easing.OutCubic } }
        width: parent.width; height: 36; horizontalAlignment: Text.AlignHCenter; text: '没有匹配的胶片'; color: p.muted
    }
    Flickable {
        id: scroller
        objectName: 'filmScroll'; width: parent.width; height: Math.max(0,rack.height-y-8)
        contentWidth: width; contentHeight: grid.height; clip: true; boundsBehavior: Flickable.StopAtBounds
        onMovingChanged: if (moving) rack.preview(0)
        Grid {
            id: grid
            columns: 2; spacing: 6; width: scroller.width-4
            Repeater {
                id: tiles; model: rack.names.length
                delegate: Item {
                    id: box
                    required property int index
                    readonly property int number: index+1
                    readonly property bool chosen: rack.stock === number
                    readonly property string sample: rack.samples[index] || ''
                    objectName: 'filmStock'+number
                    visible: rack.matches(number)
                    width: Math.floor((grid.width-6)/2); height: (width-10)/1.15+33
                    readonly property bool inView: y+height>scroller.contentY && y<scroller.contentY+scroller.height
                    function play(rank) { arrival.order=rank; arrival.reveal() }
                    function settle() { arrival.reset() }
                    MotionStagger {
                        id: arrival; objectName: 'arrival'+box.number
                        anchors.fill: parent; order: 0; inView: box.inView; motion: rack.motion
                        visible: viewer.number!==box.number
                        MotionTilt {
                            objectName: 'tilt'+box.number; anchors.fill: parent; radius: p.radius
                            surface: hit; motion: rack.motion
                            border.width: box.chosen ? 2 : 1
                            color: box.chosen ? p.selected : hit.containsMouse ? p.hover : p.field
                            border.color: box.chosen ? p.accent : hit.containsMouse ? p.track : p.rule
                            Behavior on color { enabled: rack.motion; ColorAnimation { duration: 150; easing.type: Easing.OutCubic } }
                            Item {
                                id: cover
                                x: 5; y: 5; width: parent.width-10; height: width/1.15
                                Image {
                                    anchors.fill: parent; fillMode: Image.PreserveAspectFit; mipmap: true
                                    asynchronous: true; sourceSize.width: 320
                                    visible: !rack.sheet; source: box.visible && !rack.sheet ? 'boxes/'+box.number+'.png' : ''
                                    opacity: status === Image.Ready ? 1 : 0
                                    Behavior on opacity { enabled: rack.motion; NumberAnimation { duration: 150 } }
                                }
                                Image {
                                    anchors.fill: parent; fillMode: Image.PreserveAspectFit; cache: false
                                    source: rack.visible && rack.sheet ? box.sample : ''
                                    opacity: status === Image.Ready ? 1 : 0
                                    Behavior on opacity { enabled: rack.motion; NumberAnimation { duration: 170 } }
                                }
                                Caption { anchors.centerIn: parent; visible: rack.sheet && !box.sample; text: '试片中…'; color: p.muted }
                            }
                            Caption {
                                x: 4; width: parent.width-8; anchors.bottom: parent.bottom; height: 27
                                horizontalAlignment: Text.AlignHCenter; color: box.chosen ? p.accent : p.ink
                                text: rack.names[box.index] || String(box.number); font.pixelSize: 11
                                fontSizeMode: Text.HorizontalFit; minimumPixelSize: 9
                            }
                        }
                    }
                    MouseArea {
                        id: hit
                        anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onEntered: if (!scroller.moving) { dwell.stock = box.number; dwell.restart() }
                        onExited: if (rack.hovering === box.number || dwell.stock === box.number) rack.preview(0)
                        onClicked: { search.focus = false; rack.preview(0); studio.filmSet(0,box.number) }
                    }
                    Rectangle {
                        objectName: 'filmZoom'+box.number
                        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 4
                        width: 24; height: 24; radius: p.radius; color: zoom.containsMouse ? p.selected : p.panel
                        border.color: zoom.containsMouse ? p.accent : p.rule
                        visible: viewer.number!==box.number
                        opacity: arrival.opacity
                        scale: 1
                        Image { anchors.centerIn: parent; width: 15; height: 15; source: 'icons/' + (p.silver ? 'silver' : 'dark') + '/maximize.svg'; sourceSize.width: 30; sourceSize.height: 30; fillMode: Image.PreserveAspectFit }
                        Caption { anchors.centerIn: parent; visible: false; text: '' }
                        MouseArea {
                            id: zoom; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onEntered: rack.preview(0)
                            onClicked: rack.inspect(box.number)
                        }
                    }
                }
            }
        }
        Rectangle {
            parent: scroller; x: parent.width-2; y: scroller.visibleArea.yPosition*scroller.height
            width: 2; height: scroller.visibleArea.heightRatio*scroller.height; color: p.track
            visible: scroller.contentHeight > scroller.height
        }
    }
}
