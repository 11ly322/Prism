import QtQuick

Item {
    id: view
    required property var snapshot
    required property string tool
    property string board: ''
    readonly property bool boardActive: board !== ''
    readonly property real photoWidth: photo.width
    property color ink: '#80ffcc'
    property real zoom: 1
    property real dx: 0
    property real dy: 0
    readonly property real fitRatio: boardActive ? 1 : Math.min(width / Math.max(1, snapshot.width), height / Math.max(1, snapshot.height))
    readonly property bool interacting: pointer.pressed || fingers.count > 0
    readonly property int strokeCount: strokes.length
    property var strokes: []
    property var draft: null
    property int penWidth: 4
    property var history: []
    readonly property bool canUndo: history.length > 0
    property var erasePreview: null
    property var lastErase: null
    function twoPoint(mode) { return ['arrow', 'rect', 'ellipse', 'line'].includes(mode) }
    function isDrawingTool(mode) { return mode === 'pen' || mode === 'highlighter' || twoPoint(mode) }
    readonly property bool drawable: isDrawingTool(tool)
    signal warning(string text)
    signal activity()
    signal engaged()
    signal swipe(int direction)
    property var notes: ({})
    property int boardPage: 1
    onBoardPageChanged: if (boardActive) fit()
    readonly property string pageKey: boardActive ? 'board:' + board + ':' + boardPage : snapshot.ready && !snapshot.playing ? JSON.stringify([snapshot.asset,snapshot.frame]) : ''
    property string previousKey: ''
    onPageKeyChanged: {
        if (previousKey) {
            if (strokes.length || canUndo) notes[previousKey] = { paths: strokes, undo: history }
            else delete notes[previousKey]
        }
        trail.resetTrail()
        previousKey = pageKey
        const entry = notes[pageKey]
        strokes = entry ? entry.paths : []
        history = entry ? entry.undo : []
        cancel()
    }
    clip: true

    function fit() { zoom = 1; dx = dy = 0 }
    function move(x, y) {
        const limitX = Math.max(0, (photo.width - width) / 2)
        const limitY = Math.max(0, (photo.height - height) / 2)
        dx = Math.max(-limitX, Math.min(x, limitX))
        dy = Math.max(-limitY, Math.min(y, limitY))
    }
    function transformFrom(base, ox, oy, cx, cy, scale, x, y) {
        zoom = Math.max(1, Math.min(16, base * scale))
        const ratio = zoom / base
        move(x - width/2 + (ox + width/2 - cx) * ratio,
             y - height/2 + (oy + height/2 - cy) * ratio)
        if (!boardActive && zoom > 1.6 && Math.max(snapshot.width, snapshot.height) > 3000)
            studio.action('full')
    }
    function magnify(factor, x, y) {
        if (boardActive || snapshot.ready) transformFrom(zoom, dx, dy, x, y, factor, x, y)
    }
    // Committed paths are immutable: undo snapshots share their point arrays.
    function commit(paths) {
        if (!pageKey) return
        history = history.slice(-49).concat([strokes])
        strokes = paths
        cancel()
    }
    function clearInk() {
        cancel()
        if (strokeCount) commit([])
    }
    function undo() {
        cancel()
        if (!canUndo) return
        strokes = history[history.length - 1]
        history = history.slice(0, -1)
    }
    function validNumber(n, low, high) {
        return typeof n === 'number' && isFinite(n) && n >= low && n <= high
    }
    function restoreNotes(text) {
        if (!pageKey || typeof text !== 'string' || text.length > 16777216) return false
        let data
        try { data = JSON.parse(text) } catch (e) { return false }
        if (!Array.isArray(data) || data.length > 5000) return false
        const result = []
        let count = 0
        for (const path of data) {
            if (!path || !Array.isArray(path.points) || !path.points.length) return false
            const mode = path.tool === undefined ? 'pen' : path.tool
            const size = path.width === undefined ? 4 : path.width
            count += path.points.length
            if (count > 200000 || !isDrawingTool(mode)
                || !validNumber(size, 1, 64) || typeof path.color !== 'string'
                || !/^#[0-9a-f]{6}$/i.test(path.color)
                || (twoPoint(mode) && path.points.length !== 2)) return false
            const points = []
            for (const p of path.points) {
                if (!p || !validNumber(p.x, 0, 1) || !validNumber(p.y, 0, 1)) return false
                points.push({x: p.x, y: p.y})
            }
            result.push({tool: mode, color: path.color, width: size, points: points})
        }
        commit(result)
        return true
    }
    function appendPoint(x, y) {
        if (!draft || !photo.width || !photo.height) return
        const u = Math.max(0, Math.min(1, (x - photo.x) / photo.width))
        const v = Math.max(0, Math.min(1, (y - photo.y) / photo.height))
        const pts = draft.points
        const last = pts[pts.length - 1]
        if (last && last.x === u && last.y === v) return
        if (pts.length === 2 && twoPoint(draft.tool)) pts.pop()
        pts.push({x: u, y: v})
        marks.requestPaint()
    }
    function finishStroke() {
        if (twoPoint(draft.tool)) {
            if (draft.points.length !== 2) return
        }
        let count = draft.points.length
        for (const path of strokes) count += path.points.length
        if (strokeCount >= 5000 || count > 200000) {
            warning('当前帧标注已达上限，请先保存或清理')
            return
        }
        commit(strokes.concat([draft]))
    }
    function cancel() {
        draft = erasePreview = lastErase = null
        laser.visible = false
        marks.requestPaint()
    }

    // Rendering and erasing use exactly the same outline, including arrowheads.
    function outline(path) {
        const p = path.points.map(pt => ({x: photo.x + pt.x * photo.width, y: photo.y + pt.y * photo.height}))
        const a = p[0], b = p[1]
        if (!b) return [a, {x: a.x + 0.1, y: a.y}]
        if (path.tool === 'rect') return [a, {x: b.x, y: a.y}, b, {x: a.x, y: b.y}, a]
        if (path.tool === 'ellipse') {
            const rx = (b.x-a.x)/2, ry = (b.y-a.y)/2
            const steps = Math.min(512, Math.max(32, Math.ceil(5*Math.sqrt(Math.max(Math.abs(rx), Math.abs(ry))))))
            const curve = []
            for (let i = 0; i <= steps; ++i) {
                const t = i * 2 * Math.PI / steps
                curve.push({x: a.x + rx*(1+Math.cos(t)), y: a.y + ry*(1+Math.sin(t))})
            }
            return curve
        }
        if (path.tool !== 'arrow') return p
        const angle = Math.atan2(b.y - a.y, b.x - a.x)
        const len = Math.min(Math.hypot(b.y - a.y, b.x - a.x) * 0.48, 14 + path.width * 2)
        function wing(t) { return {x: b.x - len * Math.cos(t), y: b.y - len * Math.sin(t)} }
        return [a, b, wing(angle - 0.52), b, wing(angle + 0.52)]
    }
    function nearSegment(p, a, b, radius) {
        const vx = b.x - a.x, vy = b.y - a.y
        const t = Math.max(0, Math.min(1, ((p.x-a.x)*vx + (p.y-a.y)*vy) / (vx*vx + vy*vy || 1)))
        return Math.hypot(p.x-a.x-t*vx, p.y-a.y-t*vy) <= radius
    }
    function side(a, b, p) { return (b.x-a.x)*(p.y-a.y) - (b.y-a.y)*(p.x-a.x) }
    function hit(path, a, b) {
        const pts = outline(path), r = 12 + path.width / 2
        for (let i = 1; i < pts.length; ++i) {
            const u = pts[i-1], v = pts[i]
            if ((side(a,b,u)*side(a,b,v) < 0 && side(u,v,a)*side(u,v,b) < 0)
                || nearSegment(a,u,v,r) || nearSegment(b,u,v,r)
                || nearSegment(u,a,b,r) || nearSegment(v,a,b,r)) return true
        }
        return false
    }
    function eraseAt(x, y) {
        if (!erasePreview) return
        const next = {x: x, y: y}
        erasePreview = erasePreview.filter(path => !hit(path, lastErase || next, next))
        lastErase = next
        marks.requestPaint()
    }
    onToolChanged: { cancel(); trail.resetTrail() }
    onBoardChanged: fit()
    onWidthChanged: Qt.callLater(move, dx, dy)
    onHeightChanged: Qt.callLater(move, dx, dy)

    Rectangle {
        anchors.fill: parent; visible: view.boardActive
        color: view.board === 'white' ? '#fafaf8' : '#132724'
    }
    Image {
        visible: !view.boardActive
        id: photo
        objectName: 'photo'
        width: (view.boardActive ? view.width : view.snapshot.width * view.fitRatio) * view.zoom
        height: (view.boardActive ? view.height : view.snapshot.height * view.fitRatio) * view.zoom
        x: (view.width - width) / 2 + view.dx
        y: (view.height - height) / 2 + view.dy
        source: view.snapshot.ready ? 'image://photo/' + view.snapshot.serial : ''
        cache: false
        smooth: true
    }
    // Keep the texture viewport-sized even when a large source is zoomed in.
    Canvas {
        id: marks
        anchors.fill: parent
        property rect bounds: Qt.rect(photo.x, photo.y, photo.width, photo.height)
        onBoundsChanged: if (view.strokeCount || view.draft) requestPaint()
        onPaint: {
            const c = getContext('2d')
            c.clearRect(0, 0, width, height)
            c.save()
            c.beginPath()
            c.rect(bounds.x, bounds.y, bounds.width, bounds.height)
            c.clip()
            c.lineCap = 'round'
            c.lineJoin = 'round'
            const paths = view.erasePreview || (view.draft ? view.strokes.concat([view.draft]) : view.strokes)
            for (const path of paths) {
                const p = view.outline(path)
                c.beginPath()
                c.moveTo(p[0].x, p[0].y)
                for (let i = 1; i < p.length; ++i) c.lineTo(p[i].x, p[i].y)
                c.globalAlpha = path.tool === 'highlighter' ? 0.38 : 1
                if (path.tool !== 'highlighter') {
                    c.lineWidth = path.width + 3
                    c.strokeStyle = '#66081010'
                    c.stroke()
                }
                c.lineWidth = path.width
                c.strokeStyle = path.color
                c.stroke()
            }
            c.restore()
        }
    }
    // Screen-space laser segments never enter notes or undo history.
    Canvas {
        id: trail
        objectName: 'laserTrail'
        anchors.fill: parent
        property var segments: []
        function resetTrail() {
            if (!segments.length) return
            segments = []
            decay.stop()
            requestPaint()
        }
        function add(x, y, u, v) {
            if (segments.length >= 120) segments.shift()
            segments.push({x:x, y:y, u:u, v:v, time:Date.now()})
            if (!decay.running) decay.start()
            requestPaint()
        }
        Timer {
            id: decay; interval: 24; repeat: true
            onTriggered: {
                const cutoff = Date.now() - 480
                while (trail.segments.length && trail.segments[0].time <= cutoff) trail.segments.shift()
                if (!trail.segments.length) stop()
                trail.requestPaint()
            }
        }
        onPaint: {
            const c = getContext('2d'), now = Date.now()
            c.clearRect(0, 0, width, height)
            c.lineCap = 'round'; c.strokeStyle = '#ff3955'
            for (const p of segments) {
                const strength = Math.max(0, 1 - (now-p.time)/480)
                c.globalAlpha = strength
                c.lineWidth = 1 + 6*strength
                c.beginPath(); c.moveTo(p.x,p.y); c.lineTo(p.u,p.v); c.stroke()
            }
        }
    }
    Rectangle {
        id: laser
        visible: false; width: 48; height: width; radius: 24; color: '#45ff3855'
        Rectangle {
            anchors.centerIn: parent; width: 22; height: width; radius: 11; color: '#ff3955'
            Rectangle { anchors.centerIn: parent; width: 10; height: width; radius: 5; color: 'white' }
        }
    }
    Item {
        anchors.fill: parent
        enabled: view.boardActive || view.snapshot.ready
        // After a second press the sequence stays navigation-only until all fingers lift.
        MultiPointTouchArea {
            id: fingers
            anchors.fill: parent
            z: 1
            mouseEnabled: false
            maximumTouchPoints: 10
            property int count: 0
            property bool multi: false
            property point center
            property point offset
            property real span
            property real base
            onCanceled: {
                count = 0
                multi = false
                view.cancel()
            }
            // touchUpdated only contains surviving contacts, not the release position.
            onReleased: points => {
                if (!multi && count === 1 && points.length === 1) pointer.end(points[0])
            }
            onTouchUpdated: points => {
                const live = points.filter(p => p.pressed)
                const previous = count
                count = live.length
                if (!count) {
                    multi = false
                    view.activity()
                    return
                }
                const a = live[0]
                if (count === 1) {
                    if (!previous) pointer.begin(a)
                    else if (!multi) pointer.drag(a)
                    return
                }
                if (!multi) {
                    multi = true
                    view.cancel()
                    view.engaged()
                }
                view.activity()
                if (count !== 2) return
                const b = live[1]
                const x = (a.x + b.x) / 2, y = (a.y + b.y) / 2
                const distance = Math.hypot(a.x - b.x, a.y - b.y)
                if (previous !== 2 || span < 1) {
                    center = Qt.point(x, y)
                    offset = Qt.point(view.dx, view.dy)
                    span = distance
                    base = view.zoom
                } else {
                    view.transformFrom(base, offset.x, offset.y, center.x, center.y, distance / span, x, y)
                }
            }
        }
        MouseArea {
            enabled: !fingers.count
            id: pointer
            anchors.fill: parent
            hoverEnabled: true
            property point origin
            cursorShape: view.tool === 'pan' ? (pressed ? Qt.ClosedHandCursor : Qt.ArrowCursor) : Qt.CrossCursor
            function aim(m) {
                const r = laser.width / 2
                trail.add(laser.visible ? laser.x+r : m.x, laser.visible ? laser.y+r : m.y, m.x, m.y)
                laser.x = m.x - laser.width / 2
                laser.y = m.y - laser.height / 2
                laser.visible = true
            }
            onPressed: m => begin(m)
            function begin(m) {
                view.activity()
                origin = Qt.point(m.x - view.dx, m.y - view.dy)
                if (view.tool === 'laser') aim(m)
                if (!view.pageKey || !photo.contains(photo.mapFromItem(view, m.x, m.y))) return
                if (view.tool === 'eraser') {
                    view.engaged()
                    view.erasePreview = view.strokes
                    view.eraseAt(m.x, m.y)
                } else if (view.drawable) {
                    view.engaged()
                    view.draft = {tool: view.tool, color: view.ink.toString(), points: [],
                                  width: view.penWidth * (view.tool === 'highlighter' ? 5 : 1)}
                    view.appendPoint(m.x, m.y)
                }
            }
            onPositionChanged: m => { if (pressed) drag(m); else view.activity() }
            function drag(m) {
                view.activity()
                if (view.tool === 'pan') view.move(m.x - origin.x, m.y - origin.y)
                else if (view.tool === 'laser') aim(m)
                else if (view.erasePreview) view.eraseAt(m.x, m.y)
                else view.appendPoint(m.x, m.y)
            }
            onReleased: m => end(m)
            function end(m) {
                if (view.tool === 'pan' && view.zoom === 1 && Math.abs(m.x-origin.x) > width * .12 && Math.abs(m.x-origin.x) > 1.5*Math.abs(m.y-origin.y))
                    view.swipe(m.x < origin.x ? 1 : -1)
                if (view.draft) {
                    view.appendPoint(m.x, m.y)
                    view.finishStroke()
                } else if (view.erasePreview) {
                    view.eraseAt(m.x, m.y)
                    if (view.erasePreview.length !== view.strokeCount) view.commit(view.erasePreview)
                }
                view.cancel()
                view.activity()
            }
            onCanceled: view.cancel()
            onDoubleClicked: m => {
                if (view.tool !== 'pan') { m.accepted = false; return }
                if (view.zoom > 1) view.fit()
                else view.magnify(2, m.x, m.y)
            }
            onWheel: e => {
                view.activity()
                view.magnify(Math.pow(1.2, e.angleDelta.y / 120), e.x, e.y)
            }
        }
    }
}
