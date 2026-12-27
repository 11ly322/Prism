"""Composite normalized annotations in oriented source pixels, never viewport pixels."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import math, os
from PIL import Image, ImageColor, ImageDraw
from extras import check_notes
from library import DEFAULT, identity
from media import Document, save
from rawengine import is_raw, is_prism_tiff, RawDocument, as_image


def paint(im, notes, view_width):
    if not math.isfinite(view_width) or view_width <= 0:
        raise ValueError('画布尺寸无效')
    w,h=im.size
    scale=w/view_width
    out=im.convert('RGBA')
    for row in check_notes(notes):
        kind=row.get('tool','pen')
        pts=[(p['x']*(w-1),p['y']*(h-1)) for p in row['points']]
        ink=ImageColor.getrgb(row['color'])
        weight=row.get('width',4)
        width=max(1,round(weight*scale))
        outline=max(1,round((weight+3)*scale))
        x,y=pts[0];u,v=pts[-1]
        if kind=='rect':pts=[(x,y),(u,y),(u,v),(x,v),(x,y)]
        if kind=='arrow':
            angle=math.atan2(v-y,u-x)
            size=min(math.hypot(v-y,u-x)*.48,(14+2*weight)*scale)
            def wing(a):return (u-size*math.cos(a),v-size*math.sin(a))
            pts.extend([wing(angle-.52),(u,v),wing(angle+.52)])
        # Allocate only the bounding box of a stroke. Oversample small strokes.
        pad=outline+2
        left=max(0,int(min(p[0] for p in pts))-pad);top=max(0,int(min(p[1] for p in pts))-pad)
        right=min(w,int(max(p[0] for p in pts))+pad+1);bottom=min(h,int(max(p[1] for p in pts))+pad+1)
        dims=(right-left,bottom-top)
        aa=3 if dims[0]*dims[1]<600000 else 1
        points=[(round((a-left)*aa),round((b-top)*aa)) for a,b in pts]
        def layer(diameter,color):
            mask=Image.new('L',(dims[0]*aa,dims[1]*aa));draw=ImageDraw.Draw(mask)
            diameter=max(1,diameter*aa); r=(diameter-1)/2
            if kind=='ellipse':
                (a,b),(c,d)=points
                draw.ellipse((min(a,c),min(b,d),max(a,c),max(b,d)),outline=color[3],width=diameter)
            else:
                if len(points)>1:draw.line(points,fill=color[3],width=diameter,joint='curve')
                for a,b in (points[0],points[-1]):
                    draw.ellipse((a-r,b-r,a+r,b+r),fill=color[3])
            if aa!=1:mask=mask.resize(dims,Image.Resampling.LANCZOS)
            overlay=Image.new('RGBA',dims,color);overlay.putalpha(mask)
            out.alpha_composite(overlay,(left,top))
        if kind!='highlighter': layer(outline,(8,16,16,102))
        layer(width,(*ink,97 if kind=='highlighter' else 255))
    return out if im.mode=='RGBA' else out.convert('RGB')


def export_annotated(path, frame, notes, view_width, destination, revision, options=None):
    source=Path(path); out=Path(destination)
    if identity(source)!=revision or (out.exists() and source.samefile(out)):
        raise ValueError('原片已变更或与目标重名')
    if out.suffix.lower() not in ('.jpg','.jpeg','.png'):raise ValueError('仅支持 PNG/JPEG')
    raw=is_raw(source) or is_prism_tiff(source)
    doc=RawDocument(source) if raw else Document(source)
    try:im=as_image(doc.render(DEFAULT,None)) if raw else doc.frame(frame)
    finally:doc.close()
    result=paint(im,notes,view_width)
    with NamedTemporaryFile(dir=out.parent,suffix=out.suffix,delete=False) as tmp:temp=Path(tmp.name)
    try:
        save(result,temp,options)
        os.replace(temp,out)
    finally:
        if temp.exists() and temp.parent==out.parent:temp.unlink()
