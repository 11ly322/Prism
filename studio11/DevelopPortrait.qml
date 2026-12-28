import QtQuick
import QtQuick.Layouts

Column {
    id: panel
    required property var dataState
    signal requestCrop()
    readonly property int strength: dataState.beauty || 0
    readonly property bool trimmed: !!dataState.crop && (dataState.crop[2]<1 || dataState.crop[3]<1)
    spacing: 6
    property bool expanded: false
    readonly property var profiles: [[50,50,50,50,50,50],[72,74,65,62,68,38],[29,39,36,35,28,88]]
    readonly property var controls: dataState.beautyDetails || profiles[0]
    readonly property int activeProfile: profiles.findIndex(p => p.every((v,i) => v === controls[i]))
    readonly property bool refining: expanded && strength > 0
    LabPalette { id: tone }
    RowLayout {
        width: parent.width; spacing: 6
        Chip { objectName: 'beginCrop'; label: panel.trimmed ? '调整裁切   R' : '裁切   R'; active: panel.trimmed; enabled: !panel.dataState.busy; Layout.fillWidth: true; Layout.preferredWidth: 1; onClicked: panel.requestCrop() }
        Chip { objectName: 'autoExposure'; label: '自动曝光'; enabled: !panel.dataState.busy; Layout.fillWidth: true; Layout.preferredWidth: 1; onClicked: studio.autoExposure() }
    }
    Rectangle {
        width: parent.width; height: 69 + (panel.refining ? fine.implicitHeight+8 : 0); radius: tone.radius; color: tone.field; clip: true
        Behavior on height { enabled: !!panel.dataState.motion; NumberAnimation { duration: 195; easing.type: Easing.OutCubic } }
        RowLayout {
            x: 9; y: 5; width: parent.width-18; height: 27; spacing: 6
            Rectangle { width: 4; height: 12; radius: 1; color: panel.strength ? tone.lamp : tone.track }
            Text { text: 'AI 美颜'; font.pixelSize: 12; font.weight: Font.DemiBold; color: tone.ink }
            Text {
                Layout.fillWidth: true; Layout.minimumWidth: 0; elide: Text.ElideRight
                font.pixelSize: 11; color: tone.muted
                text: !panel.strength ? '本机处理' : panel.dataState.comparing ? '原片对比' : panel.dataState.busy ? '检测中…' : panel.dataState.faces > 0 ? panel.dataState.faces+' 张脸' : '未识别'
            }
            Chip {
                objectName: 'beautyFine'; implicitHeight: 24; visible: panel.strength > 0
                label: panel.refining ? '收起' : '精调'; active: panel.refining
                onClicked: panel.expanded = !panel.expanded
            }
            Chip { objectName: 'beautySwitch'; label: panel.strength ? '关闭' : '开启'; active: panel.strength>0; implicitHeight: 24; onClicked: studio.setBeauty(panel.strength ? 0 : 35) }
        }
        RowLayout {
            x: 9; y: 34; width: parent.width-18; height: 28
            Text { text: '强度'; font.pixelSize: 11; color: tone.muted }
            Rail { id: amount; objectName: 'beautyAmount'; Layout.fillWidth: true; high: 100; value: panel.strength; onCommit: v => studio.setBeauty(Math.round(v)) }
            Text { Layout.preferredWidth: 28; horizontalAlignment: Text.AlignRight; text: Math.round(amount.current); font.family: tone.fontData; font.pixelSize: 12; color: amount.current ? tone.accent : tone.muted }
        }
        Column {
            id: fine; x: 9; y: 69; width: parent.width-18; spacing: 3
            enabled: panel.refining; opacity: panel.refining ? 1 : 0
            Behavior on opacity { enabled: !!panel.dataState.motion; NumberAnimation { duration: 145 } }
            RowLayout {
                width: parent.width; spacing: 4
                Repeater {
                    model: ['自然','净透','质感']
                    Chip {
                        required property int index
                        required property string modelData
                        objectName: 'beautyProfile'+index; label: modelData
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        active: panel.activeProfile === index
                        onClicked: studio.beautyPreset(panel.profiles[index])
                    }
                }
            }
            Repeater {
                model: ['细腻磨皮','瑕疵淡化','肤色均匀','眼下淡纹','柔光提亮','纹理保留']
                RowLayout {
                    id: row
                    required property int index
                    required property string modelData
                    width: parent.width; spacing: 6
                    Text { text: row.modelData; font.pixelSize: 11; color: tone.ink; Layout.preferredWidth: 49 }
                    Rail {
                        id: level; objectName: 'beautyDetail'+row.index; Layout.fillWidth: true; high: 100
                        value: panel.controls[row.index]
                        onCommit: v => studio.setBeautyDetail(row.index, Math.round(v))
                    }
                    Text {
                        objectName: 'beautyValue'+row.index; Layout.preferredWidth: 28; Layout.preferredHeight: 26
                        horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter
                        text: Math.round(level.current); font.family: tone.fontData; font.pixelSize: 12
                        color: level.current !== 50 ? tone.accent : tone.muted
                        MouseArea {
                            anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                            onDoubleClicked: studio.setBeautyDetail(row.index,50)
                        }
                    }
                }
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 10; color: tone.muted
                text: '按脸测光 · 眼唇保护 · 双击数值复位'
            }
        }
    }
    Item { width: 1; height: 1 }
}
