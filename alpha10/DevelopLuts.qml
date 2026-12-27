import QtQuick
import QtQuick.Window
import QtQuick.Layouts
Window {
    id: dialog
    LabPalette { id: tone }
    title: 'Prism 10 Studio · Alpha 6   /   LUT 浏览器'
    width: 860; height: 610; minimumWidth: 580; minimumHeight: 420
    visible: false; modality: Qt.WindowModal; color: tone.base
    Connections { target: looks; function onOpened() { dialog.show(); dialog.raise(); dialog.requestActivate() } }
    onVisibleChanged: if (!visible) looks.stop()
    Shortcut {sequence: 'Escape'; enabled: dialog.visible; onActivated: dialog.hide()}
    ColumnLayout {
        anchors.fill:parent; anchors.margins:22; spacing:12
        RowLayout {
            Layout.fillWidth:true
            Text {text:'LUT 浏览器';font.pixelSize:21;font.bold:true;color:tone.ink;Layout.fillWidth:true}
            Chip {objectName:'lutAdd';label:'添加 .cube';onClicked:looks.add(false)}
            Chip {objectName:'lutFolder';label:'添加文件夹';onClicked:looks.add(true)}
            Chip {objectName:'lutDone';label:'完成';primary:true;onClicked:dialog.hide()}
        }
        Text {text:looks.status; Layout.fillWidth:true;elide:Text.ElideMiddle;color:tone.muted;font.pixelSize:13}
        GridView {
            id: grid; Layout.fillWidth:true;Layout.fillHeight:true;clip:true
            cellWidth:width/Math.max(2,Math.floor(width/206));cellHeight:194
            model:looks.items;boundsBehavior:Flickable.StopAtBounds
            delegate:Item {
                required property int index
                required property var modelData
                id: cell; objectName:'lutCell'+index; width:grid.cellWidth;height:grid.cellHeight
                Rectangle {anchors.fill:parent; anchors.margins:5; radius:4; color:hit.containsMouse?tone.hover:tone.panel;border.width:cell.modelData.active?2:1;border.color:cell.modelData.active?tone.accent:tone.rule
                    Image {anchors.fill:parent; anchors.margins:9; anchors.bottomMargin:43;source:cell.modelData.src; fillMode:Image.PreserveAspectFit;cache:false}
                    Text {anchors.centerIn:parent;visible:!cell.modelData.src;text:cell.modelData.bad?'无法读取':'生成预览…';color:tone.muted}
                    Text {anchors.left:parent.left;anchors.leftMargin:12;anchors.bottom:parent.bottom;anchors.bottomMargin:13;width:parent.width-54;text:cell.modelData.name;elide:Text.ElideMiddle;color:cell.modelData.active?tone.accent:tone.ink}
                    MouseArea {id:hit;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;enabled:!!cell.modelData.src;onClicked:{looks.select(cell.index);dialog.hide()}}
                    Chip {objectName:'lutRemove'+cell.index;visible:cell.index>0;anchors.right:parent.right;anchors.bottom:parent.bottom;anchors.margins:5;label:'×';width:26;height:26;onClicked:looks.remove(cell.index)}
                }
            }
        }
        Text {text:'按当前照片预览 · 点击应用 · × 仅移出列表，不删除磁盘文件';color:tone.muted;font.pixelSize:12;wrapMode:Text.Wrap;Layout.fillWidth:true}
    }
}
