pragma ComponentBehavior: Bound
import QtQuick

// All edits are drafts in oriented source coordinates. Resize against a fixed
// opposite corner (or edge midpoint) so changing the window never moves them.
Item {
    id: crop
    objectName: 'cropSurface'
    required property real sourceW
    required property real sourceH
    property rect box: Qt.rect(0,0,1,1)
    property int preset: 0
    readonly property var labels: ['自由','原比例','1:1','3:2','4:3','16:9','2:3','3:4','9:16','4:5']
    readonly property real sourceRatio: Math.max(1,sourceW)/Math.max(1,sourceH)
    readonly property real ratio: [0,sourceRatio,1,3/2,4/3,16/9,2/3,3/4,9/16,4/5][preset]/sourceRatio
    readonly property real minW: Math.min(1,Math.max(1/Math.max(1,sourceW),Math.min(.08,30/Math.max(1,width))))
    readonly property real minH: Math.min(1,Math.max(1/Math.max(1,sourceH),Math.min(.08,30/Math.max(1,height))))
    function clamp(x,a,b) { return Math.min(b,Math.max(a,x)) }
    function restore(values) {
        preset = 0
        box = Qt.rect(values[0],values[1],values[2],values[3])
    }
    function select(i) {
        preset = i
        if (!ratio) return
        const cx = box.x + box.width/2, cy = box.y + box.height/2
        const h = Math.min(1,1/ratio,Math.max(minH,minW/ratio,Math.min(box.height,box.width/ratio)))
        const w = h*ratio
        box = Qt.rect(clamp(cx-w/2,0,1-w),clamp(cy-h/2,0,1-h),w,h)
    }
    function move(start,sx,sy,dx,dy) {
        if (!sx && !sy) {
            box = Qt.rect(clamp(start.x+dx,0,1-start.width),clamp(start.y+dy,0,1-start.height),start.width,start.height)
            return
        }
        const ax = start.x+(1-sx)*start.width/2, ay = start.y+(1-sy)*start.height/2
        const maxW = sx<0 ? ax : sx>0 ? 1-ax : 2*Math.min(ax,1-ax)
        const maxH = sy<0 ? ay : sy>0 ? 1-ay : 2*Math.min(ay,1-ay)
        let w = start.width+sx*dx, h = start.height+sy*dy
        if (ratio) {
            const k = ratio*sourceRatio
            const target = !sx ? h : !sy ? w/ratio : (w*sourceRatio*k+h)/(k*k+1)
            h = clamp(target,Math.max(minH,minW/ratio),Math.min(maxH,maxW/ratio))
            w = h*ratio
        } else {
            w = sx ? clamp(w,minW,maxW) : start.width
            h = sy ? clamp(h,minH,maxH) : start.height
        }
        box = Qt.rect(Math.max(0,ax-(1-sx)*w/2),Math.max(0,ay-(1-sy)*h/2),w,h)
    }
    component Shade: Rectangle { color: '#a808090a' }
    Shade { width: parent.width; height: frame.y }
    Shade { width: parent.width; y: frame.y+frame.height; height: parent.height-y }
    Shade { y: frame.y; height: frame.height; width: frame.x }
    Shade { y: frame.y; height: frame.height; x: frame.x+frame.width; width: parent.width-x }
    Rectangle {
        id: frame; objectName: 'cropFrame'
        x: crop.width*crop.box.x; y: crop.height*crop.box.y
        width: crop.width*crop.box.width; height: crop.height*crop.box.height
        color: 'transparent'; border.color: 'white'
        Rectangle { anchors.fill: parent; anchors.margins: 1; color: 'transparent'; border.color: '#66000000' }
        Repeater {
            model: 4
            delegate: Rectangle {
                required property int index
                width: index<2 ? 1 : frame.width; height: index<2 ? frame.height : 1
                x: index<2 ? Math.round(frame.width*(1+index)/3) : 0
                y: index<2 ? 0 : Math.round(frame.height*(index-1)/3)
                color: '#b0ffffff'
                Rectangle { x: parent.index<2 ? 1 : 0; y: parent.index<2 ? 0 : 1; width: parent.width; height: parent.height; color: '#40000000' }
            }
        }
        Repeater {
            model: 9
            delegate: Rectangle {
                required property int index
                visible: index!==4
                width: index%3===1 ? 21 : 9; height: index>=3 && index<=5 ? 21 : 9
                x: frame.width*(index%3)/2-width/2; y: frame.height*Math.floor(index/3)/2-height/2
                radius: 2; border.color: '#88000000'; color: hit.pressed ? '#ff8267' : 'white'
            }
        }
    }
    MouseArea {
        id: hit
        anchors.fill: frame; anchors.margins: -14
        hoverEnabled: true; preventStealing: true
        property point origin
        property rect start
        property int sx: 0
        property int sy: 0
        cursorShape: sx && sy ? (sx===sy ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor) : sx ? Qt.SizeHorCursor : sy ? Qt.SizeVerCursor : Qt.SizeAllCursor
        function edge(p,size) {
            const margin = Math.min(14,size*.29)
            return p<margin ? -1 : p>size-margin ? 1 : 0
        }
        function locate(m) { sx=edge(m.x-14,frame.width); sy=edge(m.y-14,frame.height) }
        onPressed: m => { locate(m); origin=mapToItem(crop,m.x,m.y); start=crop.box }
        onPositionChanged: m => {
            if (!pressed) { locate(m); return }
            const pt=mapToItem(crop,m.x,m.y)
            crop.move(start,sx,sy,(pt.x-origin.x)/crop.width,(pt.y-origin.y)/crop.height)
        }
        onCanceled: crop.box=start
    }
}
