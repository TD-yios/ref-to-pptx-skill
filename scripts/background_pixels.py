"""Check the retained pixels of local background photos before and after export.

This is a source-selection aid. Image provenance and authorisation are never
inferred from the package. Inspect warnings before delivery. No network I/O.
"""
import argparse
import json
import math
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def dimensions(pair):
    if len(pair)!=2 or any(type(v) is not int or v<=0 for v in pair):
        raise ValueError('Expected positive integer dimensions')
    return tuple(pair)


def minimum(canvas):
    w,h = dimensions(canvas)
    d = min(w,h)
    return ((1080*w+d-1)//d, (1080*h+d-1)//d)


def source_size(pixels, canvas):
    """Largest same-aspect area remaining after a simple cover crop."""
    w,h = dimensions(pixels)
    x,y = dimensions(canvas)
    return min(w,h*x//y),min(h,w*y//x)


def verdict(size, pixels):
    required = minimum(size)
    ok = all(v>=r for v,r in zip(pixels,required))
    return {'status':'meets-target' if ok else 'below-target',
            'visible_px':list(pixels), 'target_px':list(required)}


def percent(element, key):
    if element is None:
        return 0.
    t = element.get(key,'0').strip()
    r = float(t[:-1])/100 if t.endswith('%') else int(t)/100000
    if not (0<=r<1):
        raise ValueError('Unsupported crop value')
    return r


def area(fill):
    if fill.find(A+'tile') is not None:
        raise ValueError('Tiled fill')
    rect = fill.find(A+'stretch/'+A+'fillRect')
    if rect is not None and any(percent(rect,k) for k in 'ltrb'):
        raise ValueError('Inset or extended fill')
    cut = fill.find(A+'srcRect')
    w,h = (1-percent(cut,x)-percent(cut,y) for x,y in ('lr','tb'))
    if w<=0 or h<=0:
        raise ValueError('Invalid source area')
    return w,h


def picture_boxes(parent, transform=(0,0,1,1), uncertain=False):
    """Resolve nested unrotated group offsets and scales in slide coordinates."""
    ox,oy,sx,sy = transform
    for node in parent:
        if node.tag not in (P+'pic',P+'grpSp',P+'sp'):
            continue
        group = node.tag==P+'grpSp'
        if not group:
            fill = node.find(P+'blipFill') if node.tag==P+'pic' else node.find(P+'spPr/'+A+'blipFill')
            if fill is None:
                continue
        xf = node.find((P+'grpSpPr' if group else P+'spPr')+'/'+A+'xfrm')
        bad = uncertain
        try:
            if xf is None:
                raise ValueError
            bad |= bool(int(xf.get('rot','0')) % 21600000)
            off,ext = xf.find(A+'off'), xf.find(A+'ext')
            x = ox+sx*int(off.get('x'))
            y = oy+sy*int(off.get('y'))
            w,h = sx*int(ext.get('cx')),sy*int(ext.get('cy'))
            if group:
                bad |= any(xf.get(k,'0') in ('1','true') for k in ['flipH','flipV'])
                child,size = xf.find(A+'chOff'), xf.find(A+'chExt')
                dx,dy = w/int(size.get('cx')),h/int(size.get('cy'))
                coords = x-int(child.get('x'))*dx, y-int(child.get('y'))*dy, dx,dy
        except (ValueError,TypeError,AttributeError,ZeroDivisionError,OverflowError):
            # Inherited or degenerate frames need explicit inspection.
            bad,coords = True,transform
            x,y,w,h = 0,0,0,0
        if group:
            yield from picture_boxes(node,coords,bad)
        else:
            name = node.find('.//'+P+'cNvPr')
            yield (name.get('name','') if name is not None else ''),fill,(x,y,w,h),bad


def slide_layers(slide, canvas):
    bg = slide.find(P+'cSld/'+P+'bg/'+P+'bgPr/'+A+'blipFill')
    if bg is not None:
        yield 'Slide background', bg, (0,0,*canvas),False
    deck = slide.find(P+'cSld/'+P+'spTree')
    if deck is not None:
        yield from picture_boxes(deck)


def internal_images(doc, part):
    folder,name = posixpath.split(part)
    rel = posixpath.join(folder,'_rels',name+'.rels')
    try:
        doc.getinfo(rel)
    except KeyError:
        return {}
    return {link.get('Id'):posixpath.normpath(posixpath.join(folder,link.get('Target',''))).lstrip('/')
            for link in ET.fromstring(doc.read(rel))
            if link.get('Type','').endswith('/image') and link.get('TargetMode')!='External'}


def inspect_package(doc, slides, canvas):
    """Conservative on purpose. A source crop and the package crop both matter."""
    from PIL import Image
    cw,ch = dimensions(canvas)
    rows = []
    sizes = {}
    for page,part in enumerate(slides,1):
        slide = ET.fromstring(doc.read(part))
        links = internal_images(doc,part)
        for name,fill,(x,y,w,h),bad in slide_layers(slide,canvas):
            if bad and w>0 and h>0 and w*h<cw*ch*.98:
                continue
            if not bad and (w<=0 or h<=0 or x>1 or y>1 or x+w<cw-1 or y+h<ch-1):
                continue
            row = dict(page=page,name=name,status='inspect')
            rows.append(row)
            try:
                if bad:
                    raise ValueError('Check rotated, grouped or inherited geometry')
                blip = fill.find(A+'blip')
                if blip is None or blip.get(R+'embed') not in links:
                    raise ValueError('Missing or linked image')
                media = links[blip.get(R+'embed')]
                if media.lower().endswith(('.svg','.emf','.wmf')) or any(
                        e.tag.endswith('}svgBlip') for e in blip.iter()):
                    raise ValueError('Vector or alternate image')
                if media not in sizes:
                    with doc.open(media) as handle, Image.open(handle) as source:
                        sizes[media] = source.size
                iw,ih = sizes[media]
                row['embedded_px'] = [iw,ih]
                fw,fh = area(fill)
                # Oversized frames lose extra pixels outside the slide.
                px = math.floor(iw*fw*min(1,cw/w)+1e-6)
                py = math.floor(ih*fh*min(1,ch/h)+1e-6)
                row.update(verdict(canvas,(px,py)))
            except (KeyError,ValueError,OSError,OverflowError,Image.DecompressionBombError) as err:
                row['reason'] = str(err)
    return rows


def inspect_deck(path):
    from verify_pptx import ordered_slides
    with zipfile.ZipFile(path) as z:
        part = ET.fromstring(z.read('ppt/presentation.xml')).find(P+'sldSz')
        return inspect_package(z,ordered_slides(z),(int(part.get('cx')),int(part.get('cy'))))


def add_background_report(path, report):
    """Do not reject a mandated low-resolution source, logo or decorative texture."""
    try:
        rows = inspect_deck(path)
    except (OSError,ImportError,TypeError,KeyError,ValueError,ET.ParseError,zipfile.BadZipFile) as exc:
        return f'Check full-slide photo resolution manually ({exc}).'
    if not rows:
        return ''
    report['full_slide_images'] = rows
    check = sorted({str(r['page']) for r in rows if r['status']!='meets-target'},key=int)
    if check:
        return ('Review full-slide photos on pages '+', '.join(check)+
                ' in pptx-report.json. Web photos need 1080p after the final crop. Verify provenance first.')
    return ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--image',type=Path,help='Original local source (largest cover crop)')
    mode.add_argument('--pptx',type=Path,help='Inspect local full-frame pictures in the exported deck')
    parser.add_argument('--canvas',type=int,nargs=2,metavar=('WIDTH','HEIGHT'))
    parser.add_argument('--crop',type=int,nargs=4,metavar=('X','Y','WIDTH','HEIGHT'),
                        help='Optional final crop in oriented source pixels, before the cover fit')
    args=parser.parse_args()
    try:
        if args.image:
            from PIL import Image
            canvas = args.canvas or (16,9)
            with Image.open(args.image) as im:
                size = im.size[::-1] if im.getexif().get(274) in (5,6,7,8) else im.size
            cropped=size
            if args.crop:
                x,y,w,h=args.crop
                if min(x,y)<0 or x+w>size[0] or y+h>size[1]:
                    parser.error('Crop outside source image')
                cropped=(w,h)
            report = {'source_px':list(size), **verdict(canvas,source_size(cropped,canvas))}
        else:
            if args.canvas or args.crop:
                parser.error('--canvas and --crop apply to --image')
            report = inspect_deck(args.pptx)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,ET.ParseError,zipfile.BadZipFile,ImportError) as err:
        parser.exit(1,str(err)+'\n')


if __name__=='__main__':
    main()
