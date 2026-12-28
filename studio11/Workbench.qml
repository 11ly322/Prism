import QtQuick
import QtQuick.Layouts

// The landing surface for both products. It only exposes real actions and
// recent local context; it never covers the editor or a live presentation.
Item {
    id: root
    property bool stage: false
    property bool boardActive: false
    property string boardName: ''
    property var stateMap: studio.state
    property var recent: stateMap.recent || []
    signal openFile()
    signal openFolder()
    signal continueWork()
    signal exportWork()
    signal newBoard()
    LabPalette { id: tone }
    readonly property bool ready: !!stateMap.ready
    readonly property bool board: boardActive
    readonly property color line: tone.hairline
    readonly property int gap: 16
    property real reveal: 1
    NumberAnimation {
        id: revealAnim; target: root; property: 'reveal'
        from: 0; to: 1; duration: 300; easing.type: Easing.OutCubic
    }
    function restartReveal() {
        if (!studio.state.motion) { reveal = 1; return }
        reveal = 0
        revealAnim.restart()
    }
    onVisibleChanged: if (visible) restartReveal()
    Component.onCompleted: if (visible) restartReveal()
    Rectangle {
        anchors.fill: parent; color: tone.surfaceCanvas
        Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.width < 760 ? 20 : 32
        spacing: root.gap
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 4
                Text {
                    text: root.stage ? '工作台' : '工作台'
                    color: tone.ink
                    font.family: tone.fontUi
                    font.pixelSize: tone.typeSize('title', root.width)
                    font.weight: Font.DemiBold
                }
                Text {
                    text: root.stage ? '展示和画板从这里开始' : '继续手头的照片，或打开新的一组'
                    color: tone.muted
                    font.family: tone.fontUi
                    font.pixelSize: tone.typeSize('ui', root.width)
                }
            }
            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: root.gap
            Rectangle {
                id: currentPanel
                opacity: Math.min(1, root.reveal * 1.35)
                Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 640
                Layout.minimumWidth: 280
                Layout.maximumWidth: 820
                color: tone.surfacePanel
                border.width: 1
                border.color: root.line
                radius: tone.radiusPanel
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 24
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: '当前状态'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width) }
                        Item { Layout.fillWidth: true }
                        Text {
                            visible: root.ready
                            text: stateMap.saved ? '编辑库可写' : '临时会话'
                            color: stateMap.saved ? tone.success : tone.muted
                            font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', root.width)
                        }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: root.line }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 180
                        color: tone.surfaceField
                        border.width: 1; border.color: root.line
                        radius: tone.radiusViewport
                        Image {
                            anchors.fill: parent; anchors.margins: 12
                            source: root.ready && !root.stage ? 'image://photo/' + stateMap.serial : ''
                            fillMode: Image.PreserveAspectFit
                            cache: false; asynchronous: true; smooth: true
                        }
                        Column {
                            anchors.centerIn: parent
                            visible: !root.ready
                            spacing: 8
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: root.stage ? '还没有可展示的画面' : '还没有打开照片'
                                color: tone.muted; font.family: tone.fontUi
                                font.pixelSize: tone.typeSize('ui', root.width)
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        visible: root.ready
                        Text {
                            text: root.stage ? (root.board ? root.boardName || '画板' : stateMap.name) : stateMap.name
                            color: tone.ink; font.family: tone.fontDisplay
                            font.pixelSize: tone.typeSize('title', root.width); font.weight: Font.DemiBold
                            elide: Text.ElideMiddle; Layout.fillWidth: true
                        }
                        Text {
                            text: root.stage ? (root.board ? '仅本次演示保留，退出前导出' : stateMap.info || '本地演示画面') : (stateMap.info || '本地照片')
                            color: tone.muted; font.family: tone.fontUi
                            font.pixelSize: tone.typeSize('ui', root.width)
                            elide: Text.ElideRight; Layout.fillWidth: true
                        }
                        RowLayout {
                            spacing: 8
                            UiButton { label: root.stage ? '继续展示' : '继续调整'; icon: 'sliders-horizontal'; primary: true; onClicked: root.continueWork() }
                            UiButton { label: '导出副本'; icon: 'upload'; visible: !root.stage; onClicked: root.exportWork() }
                        }
                    }
                }
            }

            ColumnLayout {
                id: sidePanel
                opacity: Math.max(0, Math.min(1, root.reveal * 1.35 - .35))
                Layout.preferredWidth: 320
                Layout.minimumWidth: 250
                Layout.fillHeight: true
                spacing: root.gap
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: nextColumn.implicitHeight + 40
                    color: tone.surfacePanel; border.width: 1; border.color: root.line; radius: tone.radiusPanel
                    Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    ColumnLayout {
                        id: nextColumn; anchors.fill: parent; anchors.margins: 20; spacing: 8
                        Text { text: '下一步'; color: tone.ink; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width); font.weight: Font.DemiBold }
                        Rectangle { Layout.fillWidth: true; height: 1; color: root.line }
                        Text {
                            text: root.stage ? (root.board ? '继续编辑当前画板，或导出这一页。' : root.ready ? '继续展示，或更换照片。' : '打开照片或文件夹。') : (root.ready ? '继续当前照片，或在导出中另存一份。' : '打开照片，或从文件夹开始选片。')
                            color: tone.muted; font.family: tone.fontUi
                            font.pixelSize: tone.typeSize('ui', root.width); wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                        UiButton { label: root.ready ? (root.stage ? '继续展示' : '继续调整') : '打开照片'; icon: root.ready ? 'arrow-right' : 'image'; primary: true; Layout.fillWidth: true; onClicked: root.ready ? root.continueWork() : root.openFile() }
                        UiButton { label: '打开文件夹'; icon: 'folder-open'; Layout.fillWidth: true; onClicked: root.openFolder() }
                        UiButton { label: '新建画板'; icon: 'presentation'; visible: root.stage; Layout.fillWidth: true; onClicked: root.newBoard() }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 160
                    color: tone.surfacePanel; border.width: 1; border.color: root.line; radius: tone.radiusPanel
                    Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 20; spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: '最近'; color: tone.ink; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width); font.weight: Font.DemiBold }
                            Item { Layout.fillWidth: true }
                            UiButton { label: '清空'; ghost: true; compact: true; visible: root.recent.length > 0; onClicked: studio.clearRecent() }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: root.line }
                        Text {
                            visible: root.recent.length === 0
                            text: '打开过的照片和文件夹会出现在这里。'
                            color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width); wrapMode: Text.WordWrap; Layout.fillWidth: true
                        }
                        Repeater {
                            model: root.recent.slice(0, 6)
                            delegate: Item {
                                required property var modelData
                                required property int index
                                readonly property int recentIndex: index
                                Layout.fillWidth: true; Layout.preferredHeight: 42
                                Rectangle {
                                    anchors.fill: parent; color: recentHit.containsMouse ? tone.surfaceHover : 'transparent'; radius: tone.radius
                                    Behavior on color { enabled: studio.state.motion; ColorAnimation { duration: tone.motionQuick; easing.type: Easing.OutCubic } }
                                }
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 4; spacing: 8
                                    Image {
                                        width: 16; height: 16
                                        source: 'icons/' + (tone.silver ? 'silver' : 'dark') + '/' + (modelData.kind === 'folder' ? 'folder-open' : 'image') + '.svg'
                                        sourceSize.width: 32; sourceSize.height: 32
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 0
                                        Text { text: modelData.name || modelData.path; color: tone.ink; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', root.width); elide: Text.ElideRight; Layout.fillWidth: true }
                                        Text { text: modelData.path; color: tone.muted; font.family: tone.fontData; font.pixelSize: tone.typeSize('caption', root.width); elide: Text.ElideMiddle; Layout.fillWidth: true }
                                    }
                                    Image {
                                        width: 14; height: 14; source: 'icons/' + (tone.silver ? 'silver' : 'dark') + '/arrow-right.svg'
                                        sourceSize.width: 28; sourceSize.height: 28
                                    }
                                }
                                MouseArea {
                                    id: recentHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: studio.openRecent(recentIndex)
                                }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
            }
        }
    }
}
