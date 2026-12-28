import QtQuick

// Orthographic 3D box: transform the four corners of each oriented plane, cull
// the back faces, then draw affine textured faces with a fixed key light.
Item {
    id: root
    required property int stock
    property real yaw: -.5
    property real pitch: .29
    readonly property url atlas: Qt.resolvedUrl('boxes/faces/'+stock+'.jpg')
    onYawChanged: surface.requestPaint()
    onPitchChanged: surface.requestPaint()
    function home(){ yaw=-.5; pitch=.29 }
    Canvas {
        id: surface; objectName:'carton3d';anchors.fill: parent
        property bool ready: false
        Component.onCompleted: loadImage(root.atlas)
        onImageLoaded: {ready=isImageLoaded(root.atlas);requestPaint()}
        onPaint: {
            const ctx=getContext('2d');ctx.reset();ctx.clearRect(0,0,width,height)
            if (!ready || !width || !height) return
            const cy=Math.cos(root.yaw),sy=Math.sin(root.yaw),cx=Math.cos(root.pitch),sx=Math.sin(root.pitch)
            const unit=.83*Math.min(width/1030,height/1030)
            function project(a,b,c){
                let z=cy*c-sy*a
                return [width/2+unit*(cy*a+sy*c),height/2+unit*(cx*b+sx*z),z*cx-sx*b]
            }
            const x=460,y=400,z=180
            const v=[project(-x,-y,z),project(x,-y,z),project(x,y,z),project(-x,y,z),
                     project(-x,-y,-z),project(x,-y,-z),project(x,y,-z),project(-x,y,-z)]
            function plane(i,j,k,u,t,w,h){
                const a=v[i],b=v[j],d=v[k];const ax=b[0]-a[0],ay=b[1]-a[1],bx=d[0]-a[0],by=d[1]-a[1]
                const area=ax*by-ay*bx
                if (area < 1) return
                const factor=area/(unit*unit*w*h)
                ctx.save();ctx.transform(ax/w,ay/w,bx/h,by/h,a[0],a[1])
                ctx.drawImage(root.atlas,u,t,w,h,0,0,w,h)
                ctx.fillStyle='rgba(12,10,8,'+Math.max(.01,.41*(1-factor))+')';ctx.fillRect(0,0,w,h)
                const sheen=ctx.createLinearGradient(0,0,w,h)
                sheen.addColorStop(0,'rgba(255,250,218,.16)');sheen.addColorStop(.6,'rgba(255,252,225,0)');sheen.addColorStop(1,'rgba(25,12,4,.10)')
                ctx.fillStyle=sheen;ctx.fillRect(0,0,w,h);ctx.lineWidth=3;ctx.strokeStyle='rgba(40,20,12,.38)';ctx.strokeRect(0,0,w,h);ctx.restore()
            }
            plane(0,1,3,0,0,920,800);plane(5,4,6,920,0,920,800)
            plane(4,5,0,0,800,920,360);plane(3,2,7,0,800,920,360)
            plane(5,6,1,920,800,800,360);plane(0,3,4,920,800,800,360)
        }
    }
    MouseArea {
        anchors.fill:parent;cursorShape:pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor
        property real x0;property real y0
        onPressed:m=>{x0=m.x;y0=m.y}
        onPositionChanged:m=>{if(pressed){root.yaw+=(m.x-x0)*.009;root.pitch=Math.max(-1.5,Math.min(1.5,root.pitch+(m.y-y0)*.008));x0=m.x;y0=m.y}}
        onDoubleClicked:root.home()
        onWheel:e=>{root.yaw+=e.angleDelta.y/600;e.accepted=true}
    }
    Text {anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;color:studio.state.silver?'#424345':'#bbb';font.pixelSize:12;text:surface.ready?'拖动旋转   /   双击复位':'正在载入包装…'}
}
