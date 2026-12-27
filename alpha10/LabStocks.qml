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
    }
    onQueryChanged: rewind()
    onCategoryChanged: rewind()
    function inspect(n) {
        preview(0)
        search.focus = false
        viewer.number = n
        viewer.show()
        viewer.raise()
        viewer.requestActivate()
    }
    Window {
        id: viewer; objectName: 'filmBoxViewer'
        property int number: 0
        title: 'Prism 10 Studio · Alpha 6   /   '+(rack.names[number-1] || '')
        width: Math.min(820,Screen.width*.8); height: Math.min(760,Screen.height*.85)
        minimumWidth: 320; minimumHeight: 300; modality: Qt.WindowModal; color: p.base
        Shortcut { sequence: 'Escape'; enabled: viewer.visible; onActivated: viewer.hide() }
        Image {
            anchors.fill: parent; anchors.margins: 16; anchors.bottomMargin: 66
            source: viewer.visible ? 'boxes/'+viewer.number+'.png' : ''
            fillMode: Image.PreserveAspectFit; mipmap: true; asynchronous: true
            opacity: status === Image.Ready ? 1 : 0
            scale: .95+.05*opacity
            Behavior on opacity { enabled: rack.motion; NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
        }
        Rectangle {
            anchors.bottom: parent.bottom; width: parent.width; height: 54; color: p.panel
            Caption {
                x: 16; width: parent.width-100; height: parent.height; font.pixelSize: 14; font.bold: true
                text: String(viewer.number).padStart(2,'0')+'   /   '+(rack.names[viewer.number-1] || '')
            }
            Chip { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; label: '关闭'; onClicked: viewer.hide() }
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
    onVisibleChanged: if (!visible) { preview(0); search.focus = false; viewer.hide() }
    onEnabledChanged: if (!enabled) preview(0)
    onSheetChanged: preview(0)
    LabPalette { id: p }
    spacing: 8
    component Caption: Text {
        font.family: 'Microsoft YaHei UI'; font.pixelSize: 11; color: p.ink
        elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText
    }
    Item {
        width: parent.width; height: 30
        Caption { height: parent.height; text: '胶片库'; font.pixelSize: 13; font.bold: true }
        Caption { anchors.right: parent.right; height: parent.height; text: 'FILM   '+rack.resultCount+' / '+rack.names.length; font.letterSpacing: 1; color: p.muted }
    }
    Row {
        width: parent.width; spacing: 4
        Chip { objectName: 'filmBoxes'; width: (parent.width-4)/2; label: '胶片盒'; active: !rack.sheet; onClicked: rack.switchMode(false) }
        Chip { objectName: 'filmSheet'; width: (parent.width-4)/2; label: '试片'; active: rack.sheet; onClicked: rack.switchMode(true) }
    }
    Rectangle {
        width: parent.width; height: 29; radius: 4; color: p.field
        border.color: search.activeFocus ? p.accent : p.rule
        Behavior on border.color { enabled: rack.motion; ColorAnimation { duration: 110 } }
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
    Caption { visible: !rack.resultCount; width: parent.width; height: 36; horizontalAlignment: Text.AlignHCenter; text: '没有匹配的胶片'; color: p.muted }
    Flickable {
        id: scroller
        objectName: 'filmScroll'; width: parent.width; height: Math.max(0,rack.height-y-8)
        contentWidth: width; contentHeight: grid.height; clip: true; boundsBehavior: Flickable.StopAtBounds
        onMovingChanged: if (moving) rack.preview(0)
        Grid {
            id: grid
            columns: 2; spacing: 6; width: scroller.width-4
            Repeater {
                model: rack.names.length
                delegate: Rectangle {
                    id: box
                    required property int index
                    readonly property int number: index+1
                    readonly property bool chosen: rack.stock === number
                    readonly property string sample: rack.samples[index] || ''
                    objectName: 'filmStock'+number
                    visible: rack.matches(number)
                    border.width: chosen ? 2 : 1
                    width: Math.floor((grid.width-6)/2); height: cover.height+33; radius: 4
                    color: chosen ? p.selected : hit.containsMouse ? p.hover : p.field
                    border.color: chosen ? p.accent : hit.containsMouse ? p.track : p.rule
                    Behavior on color { enabled: rack.motion; ColorAnimation { duration: 120 } }
                    Item {
                        id: cover
                        x: 5; y: 5; width: parent.width-10; height: width/1.15
                        scale: hit.pressed ? .96 : hit.containsMouse ? 1.04 : 1
                        Behavior on scale { enabled: rack.motion; NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }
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
                        width: 24; height: 24; radius: 12; color: zoom.containsMouse ? p.selected : p.panel
                        border.color: zoom.containsMouse ? p.accent : p.rule
                        scale: zoom.pressed ? .9 : zoom.containsMouse ? 1.12 : 1
                        Behavior on scale { enabled: rack.motion; NumberAnimation { duration: 130; easing.type: Easing.OutCubic } }
                        Caption { anchors.centerIn: parent; text: '⤢'; font.family: 'Segoe UI Symbol'; font.pixelSize: 16; color: zoom.containsMouse ? p.accent : p.ink }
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
