import QtQuick
import QtQuick.Layouts

// LUT picker is a right-hand detail drawer, not an independent modal window.
Item {
    id: dialog
    anchors.fill: parent
    z: 420
    readonly property bool motion: !!studio.state.motion
    opacity: looks.isOpen ? 1 : 0
    visible: opacity > .001
    enabled: looks.isOpen
    Behavior on opacity { enabled: dialog.motion; NumberAnimation { duration: tone.motionDrawer; easing.type: Easing.OutCubic } }
    LabPalette { id: tone }
    onVisibleChanged: if (!visible && looks.isOpen) looks.close()
    Shortcut { sequence: 'Escape'; enabled: dialog.visible; onActivated: looks.close() }
    Rectangle {
        anchors.fill: parent; color: '#99000000'
        MouseArea { anchors.fill: parent; onClicked: looks.close() }
    }
    Rectangle {
        id: lutTray
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: Math.min(430, dialog.width - 24)
        color: tone.surfacePanel; border.width: 1; border.color: tone.hairline
        radius: tone.radiusPanel
        transform: Translate { x: looks.isOpen ? 0 : 18; Behavior on x { enabled: dialog.motion; NumberAnimation { duration: tone.motionDrawer; easing.type: Easing.OutCubic } } }
        Behavior on color { enabled: dialog.motion; ColorAnimation { duration: tone.motionStandard; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 22; spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Text { text: 'LUT'; color: tone.ink; font.family: tone.fontUi; font.pixelSize: tone.typeSize('title', dialog.width); font.weight: Font.DemiBold; Layout.fillWidth: true }
                Chip { objectName: 'lutDone'; label: '完成'; icon: 'x'; primary: true; onClicked: looks.close() }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: tone.hairline }
            RowLayout {
                Layout.fillWidth: true
                Chip { objectName: 'lutAdd'; label: '添加 .cube'; onClicked: looks.add(false) }
                Chip { objectName: 'lutFolder'; label: '添加文件夹'; onClicked: looks.add(true) }
                Item { Layout.fillWidth: true }
            }
            Text { text: looks.status; Layout.fillWidth: true; elide: Text.ElideMiddle; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('ui', dialog.width) }
            GridView {
                id: grid; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                cellWidth: width / Math.max(2, Math.floor(width / 206)); cellHeight: 194
                model: looks.items; boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    required property int index
                    required property var modelData
                    id: cell; objectName: 'lutCell' + index; width: grid.cellWidth; height: grid.cellHeight
                    Rectangle {
                        anchors.fill: parent; anchors.margins: 5; radius: tone.radius
                        color: hit.containsMouse ? tone.surfaceHover : tone.surfaceField
                        border.width: 1; border.color: cell.modelData.active ? tone.accentCopper : tone.hairline
                        Image { anchors.fill: parent; anchors.margins: 9; anchors.bottomMargin: 43; source: cell.modelData.src; fillMode: Image.PreserveAspectFit; cache: false }
                        Text { anchors.centerIn: parent; visible: !cell.modelData.src; text: cell.modelData.bad ? '无法读取' : '生成预览…'; color: tone.muted; font.family: tone.fontUi }
                        Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 13; width: parent.width - 54; text: cell.modelData.name; elide: Text.ElideMiddle; color: cell.modelData.active ? tone.accent : tone.ink; font.family: tone.fontUi }
                        MouseArea { id: hit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !!cell.modelData.src; onClicked: { looks.select(cell.index); looks.close() } }
                        Chip { objectName: 'lutRemove' + cell.index; visible: cell.index > 0; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 5; label: '×'; width: 28; height: 28; onClicked: looks.remove(cell.index) }
                    }
                }
            }
            Text { text: '按当前照片预览 · 点击应用 · × 仅移出列表，不删除磁盘文件'; color: tone.muted; font.family: tone.fontUi; font.pixelSize: tone.typeSize('caption', dialog.width); wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
    }
}
