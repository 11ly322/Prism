pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

// Secondary tools live in one right-hand drawer. Main tasks stay in the top
// navigation; backend modules are no longer presented as equal cards.
FocusScope {
    id: hub
    objectName: 'workspacesPanel'
    property bool opened: false
    property bool stage: false
    signal prepare()
    function select(key) { hub.opened=false; hub.prepare(); studio.openTool(key) }
    function toggle() { if (!opened) { prepare(); opened=true; forceActiveFocus() } else opened=false }
    onOpenedChanged: if (!opened) focus=false
    LabPalette { id: p }
    readonly property bool motion: !!studio.state.motion
    opacity: opened ? 1 : 0
    visible: opacity > .001
    enabled: opened
    z: 2000
    Behavior on opacity { enabled: hub.motion; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    Keys.onShortcutOverride: e => { if (hub.opened) e.accepted=true }
    Keys.onPressed: e => { if (e.key===Qt.Key_Escape) hub.opened=false; e.accepted=true }
    ListModel {
        id: studioRows
        ListElement { keyName:"catalog"; title:"图库与选片"; detail:"目录、筛选与虚拟副本"; keyLabel:"F2"; needsPhoto:false; group:"照片与选择" }
        ListElement { keyName:"develop"; title:"专业显影"; detail:"光学、细节与色彩"; keyLabel:"F3"; needsPhoto:true; group:"显影与修饰" }
        ListElement { keyName:"local"; title:"局部与修复"; detail:"蒙版、人物与修饰"; keyLabel:"F4"; needsPhoto:true; group:"显影与修饰" }
        ListElement { keyName:"negative"; title:"底片与印放"; detail:"片基、反转与密度"; keyLabel:"F5"; needsPhoto:true; group:"显影与修饰" }
        ListElement { keyName:"compute"; title:"计算摄影"; detail:"图像增强与多张合成"; keyLabel:"F6"; needsPhoto:false; group:"输出与协作" }
        ListElement { keyName:"delivery"; title:"批量交付"; detail:"队列、规格与水印"; keyLabel:"F7"; needsPhoto:false; group:"输出与协作" }
        ListElement { keyName:"connect"; title:"联机与扩展"; detail:"接片、外编与扩展"; keyLabel:"F9"; needsPhoto:false; group:"输出与协作" }
        ListElement { keyName:"proof"; title:"双屏选片"; detail:"比较、标记与客户交接"; keyLabel:"F8"; needsPhoto:false; group:"输出与协作" }
        ListElement { keyName:"system"; title:"系统中心"; detail:"更新、备份与显示"; keyLabel:"F12"; needsPhoto:false; group:"系统" }
    }
    ListModel {
        id: stageRows
        ListElement { keyName:"proof"; title:"双屏选片"; detail:"比较、标记与客户交接"; keyLabel:"F8"; needsPhoto:false; group:"图库与评审" }
        ListElement { keyName:"system"; title:"系统中心"; detail:"更新、缓存与备份"; keyLabel:"F12"; needsPhoto:false; group:"系统" }
    }
    Rectangle { anchors.fill: parent; color: '#99000000' }
    MouseArea { anchors.fill: parent; onClicked: hub.opened=false; onWheel: e=>e.accepted=true }
    Rectangle {
        id: tray
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: Math.min(390, hub.width - 24)
        color: p.surfacePanel; border.width: 1; border.color: p.hairline
        radius: p.radiusPanel
        transform: Translate { x: hub.opened ? 0 : 18; Behavior on x { enabled: hub.motion; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } } }
        Behavior on color { enabled: hub.motion; ColorAnimation { duration: 180; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 22; spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Text { text: '工具'; color: p.ink; font.family: p.fontUi; font.pixelSize: p.typeSize('title', hub.width); font.weight: Font.DemiBold }
                Item { Layout.fillWidth: true }
                Chip { label: '关闭'; icon: 'x'; onClicked: hub.opened=false }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: p.hairline }
            Text {
                Layout.fillWidth: true; color: p.muted; font.family: p.fontUi; font.pixelSize: p.typeSize('ui', hub.width); wrapMode: Text.WordWrap
                text: hub.stage ? '选片评审和系统工具。' : '高级工具按任务分组；旧的 F2–F12 快捷键仍然有效。'
            }
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true
                contentWidth: width; contentHeight: list.height; clip: true; boundsBehavior: Flickable.StopAtBounds
                Column {
                    id: list; width: parent.width; spacing: 4
                    Repeater {
                        id: toolRepeater; objectName: 'toolRepeater'
                        model: hub.stage ? stageRows : studioRows
                        delegate: Item {
                            id: rowItem
                            required property string keyName
                            required property string title
                            required property string detail
                            required property string keyLabel
                            required property bool needsPhoto
                            required property string group
                            required property int index
                            readonly property bool first: index === 0 || (hub.stage ? stageRows.get(index - 1).group : studioRows.get(index - 1).group) !== group
                            width: list.width; height: (first ? 32 : 0) + 58
                            Text {
                                visible: rowItem.first
                                text: rowItem.group; color: p.muted; font.family: p.fontUi
                                font.pixelSize: p.typeSize('caption', hub.width)
                                anchors.top: parent.top; anchors.topMargin: 8
                            }
                            Rectangle {
                                objectName: 'workspace_' + rowItem.keyName
                                y: rowItem.first ? 32 : 0
                                width: parent.width; height: 58; radius: p.radius
                                enabled: !rowItem.needsPhoto || studio.state.ready
                                opacity: enabled ? 1 : .42
                                color: tap.containsMouse ? p.surfaceHover : 'transparent'
                                border.width: 1; border.color: tap.containsMouse ? p.accent : 'transparent'
                                Column {
                                    anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                                    Text { text: rowItem.title; color: p.ink; font.family: p.fontUi; font.pixelSize: p.typeSize('ui', hub.width); font.weight: Font.Medium }
                                    Text { text: rowItem.detail; color: p.muted; font.family: p.fontUi; font.pixelSize: p.typeSize('caption', hub.width) }
                                }
                                Text {
                                    anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                                    text: rowItem.keyLabel; color: p.muted; font.family: p.fontData; font.pixelSize: p.typeSize('caption', hub.width)
                                }
                                MouseArea { id: tap; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: hub.select(rowItem.keyName) }
                            }
                        }
                    }
                    Shortcut { sequence: 'F2'; enabled: !hub.stage && !hub.opened && hub.enabled; onActivated: hub.select('catalog') }
                    Shortcut { sequence: 'F3'; enabled: !hub.stage && !hub.opened && hub.enabled && studio.state.ready; onActivated: hub.select('develop') }
                    Shortcut { sequence: 'F4'; enabled: !hub.stage && !hub.opened && hub.enabled && studio.state.ready; onActivated: hub.select('local') }
                    Shortcut { sequence: 'F5'; enabled: !hub.stage && !hub.opened && hub.enabled && studio.state.ready; onActivated: hub.select('negative') }
                    Shortcut { sequence: 'F6'; enabled: !hub.stage && !hub.opened && hub.enabled; onActivated: hub.select('compute') }
                    Shortcut { sequence: 'F7'; enabled: !hub.stage && !hub.opened && hub.enabled; onActivated: hub.select('delivery') }
                    Shortcut { sequence: 'F8'; enabled: !hub.opened && hub.enabled; onActivated: hub.select('proof') }
                    Shortcut { sequence: 'F9'; enabled: !hub.stage && !hub.opened && hub.enabled; onActivated: hub.select('connect') }
                    Shortcut { sequence: 'F12'; enabled: !hub.opened && hub.enabled; onActivated: hub.select('system') }
                }
            }
        }
    }
}
